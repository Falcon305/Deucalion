"""Local checkout workload. Each incident has its own versioned fault switch."""

import os
import time
from contextlib import contextmanager
from pathlib import Path

import httpx
import psycopg
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.trace import StatusCode
from prometheus_client import Counter, start_http_server
from psycopg.rows import dict_row

provider = TracerProvider(resource=Resource.create({"service.name": "checkout"}))
tracer = provider.get_tracer("checkout")
requests = Counter("checkout_requests", "Synthetic checkout requests", ["outcome"])


def connect():
    return psycopg.connect(
        os.getenv(
            "DATABASE_URL", "postgresql://postgres:local-demo@localhost:55432/postgres"
        ),
        row_factory=dict_row,
    )


@contextmanager
def scoped(workspace):
    with connect() as db:
        db.execute("SET LOCAL ROLE deucalion_request")
        db.execute("SELECT set_config('deucalion.workspace',%s,true)", (workspace,))
        yield db


def initialize():
    with connect() as db:
        db.execute("""
        SELECT pg_advisory_xact_lock(7245001);
        CREATE TABLE IF NOT EXISTS incident (
          id serial PRIMARY KEY, fingerprint text UNIQUE, opened float8 NOT NULL,
          fault boolean DEFAULT true, version int DEFAULT 1,
          state text DEFAULT 'Investigating', report jsonb, proposal jsonb, decision jsonb,
          applied float8, windows jsonb DEFAULT '[]', started boolean DEFAULT false
        );
        ALTER TABLE incident ADD COLUMN IF NOT EXISTS scenario text DEFAULT 'checkout';
        CREATE TABLE IF NOT EXISTS run_event (
          id bigserial PRIMARY KEY, incident int NOT NULL REFERENCES incident ON DELETE CASCADE,
          at float8 NOT NULL, stage text NOT NULL, status text NOT NULL,
          attempt int NOT NULL, duration_ms float8, fields jsonb NOT NULL
        );
        CREATE INDEX IF NOT EXISTS run_event_incident ON run_event(incident,at,id);
        CREATE TABLE IF NOT EXISTS sample (
          incident int REFERENCES incident, observed float8, total int, errors int,
          trace text, PRIMARY KEY (incident,observed)
        );
        CREATE TABLE IF NOT EXISTS receipts (
          action text PRIMARY KEY, incident int UNIQUE REFERENCES incident, applied float8
        );
        """)
        db.execute(Path(__file__).with_name("workspace.sql").read_text())


def checkout(fault, index):
    with tracer.start_as_current_span("POST /checkout") as root:
        with tracer.start_as_current_span("payment.authorize") as payment:
            failed = fault and index % 3 == 0
            if failed:
                payment.set_attribute("error.type", "upstream_timeout")
                payment.set_status(StatusCode.ERROR, "upstream timeout")
                root.set_status(StatusCode.ERROR)
            requests.labels("error" if failed else "ok").inc()
            return failed, format(root.get_span_context().trace_id, "032x")


def traffic():
    initialize()
    connected = os.getenv("DEUCALION_CONNECTED") == "1"
    if connected:
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import (
            OTLPSpanExporter,
        )
        from opentelemetry.sdk.trace.export import BatchSpanProcessor

        exporter = OTLPSpanExporter(
            endpoint="http://127.0.0.1:14318/v1/traces", timeout=2
        )
        provider.add_span_processor(
            BatchSpanProcessor(exporter, schedule_delay_millis=250)
        )
    if "DEUCALION_ACCESS_FILE" not in os.environ:
        start_http_server(18081)
    while True:
        messages = []
        with connect() as db:
            active = db.execute(
                "SELECT id, fault FROM incident WHERE state IN ('Investigating','Review','Verifying') FOR SHARE"
            ).fetchall()
            for row in active:
                batch = [checkout(row["fault"], i) for i in range(6)]
                db.execute(
                    "INSERT INTO sample VALUES (%s,%s,6,%s,%s)",
                    (
                        row["id"],
                        time.time(),
                        sum(error for error, _ in batch),
                        batch[0][1],
                    ),
                )
                if connected and batch[0][0]:
                    messages.append(
                        [
                            str(time.time_ns()),
                            f"incident={row['id']} payment.authorize timeout trace={batch[0][1]}",
                        ]
                    )
        if messages:
            try:
                httpx.post(
                    "http://127.0.0.1:13100/loki/api/v1/push",
                    json={
                        "streams": [
                            {"stream": {"service": "checkout"}, "values": messages}
                        ]
                    },
                    timeout=0.5,
                ).raise_for_status()
            except httpx.HTTPError:
                print("Loki delivery failed", flush=True)
        time.sleep(1)


if __name__ == "__main__":
    traffic()

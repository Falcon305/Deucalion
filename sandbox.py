"""Local checkout workload. Each incident has its own versioned fault switch."""

import os
import time

import psycopg
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.trace import StatusCode
from prometheus_client import Counter, start_http_server
from psycopg.rows import dict_row

tracer = TracerProvider().get_tracer("checkout")
requests = Counter("checkout_requests", "Synthetic checkout requests", ["outcome"])


def connect():
    return psycopg.connect(
        os.getenv(
            "DATABASE_URL", "postgresql://postgres:local-demo@localhost:55432/postgres"
        ),
        row_factory=dict_row,
    )


def initialize():
    with connect() as db:
        db.execute("""
        CREATE TABLE IF NOT EXISTS incident (
          id serial PRIMARY KEY, fingerprint text UNIQUE, opened float8 NOT NULL,
          fault boolean DEFAULT true, version int DEFAULT 1,
          state text DEFAULT 'Investigating', report jsonb, proposal jsonb, decision jsonb,
          applied float8, windows jsonb DEFAULT '[]', started boolean DEFAULT false
        );
        CREATE TABLE IF NOT EXISTS sample (
          incident int REFERENCES incident, observed float8, total int, errors int,
          trace text, PRIMARY KEY (incident,observed)
        );
        CREATE TABLE IF NOT EXISTS receipts (
          action text PRIMARY KEY, incident int UNIQUE REFERENCES incident, applied float8
        );
        """)


def checkout(fault, index):
    with tracer.start_as_current_span("POST /checkout") as root:
        with tracer.start_as_current_span("payment.authorize") as payment:
            failed = fault and index % 3 == 0
            if failed:
                payment.set_status(StatusCode.ERROR, "upstream timeout")
                root.set_status(StatusCode.ERROR)
            requests.labels("error" if failed else "ok").inc()
            return failed, format(root.get_span_context().trace_id, "032x")


def traffic():
    initialize()
    start_http_server(18081)
    while True:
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
        time.sleep(1)


if __name__ == "__main__":
    traffic()

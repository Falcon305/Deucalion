"""Local sandbox telemetry. Only fixed queries and allowlisted fields cross into reports."""

import math
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor

import httpx
import psycopg

from github_evidence import github_changes
from run_log import timed_read
from sandbox import connect

JAEGER = "http://127.0.0.1:16686"
LOKI = "http://127.0.0.1:13100/loki/api/v1"
PROM = "http://127.0.0.1:19090"


def database():
    with connect() as db:
        db.execute("SET TRANSACTION READ ONLY")
        db.execute("SET LOCAL statement_timeout = '2s'")
        row = db.execute("""SELECT count(*) AS sessions,
            count(*) FILTER (WHERE wait_event_type='Lock') AS waiting
            FROM pg_stat_activity WHERE datname=current_database()""").fetchone()
    return {
        "detail": f"{row['sessions']} sessions, {row['waiting']} waiting for a lock in the sandbox database."
    }


def metrics(client, cutoff):
    query = 'sum by (outcome) (checkout_requests_total{job="checkout"})'
    data = (
        client.get(
            PROM + "/api/v1/query_range",
            params=dict(query=query, start=cutoff - 60, end=cutoff, step=5),
        )
        .raise_for_status()
        .json()
    )
    series = {}
    for result in data["data"]["result"]:
        label = result["metric"]["outcome"]
        if label in ("ok", "error"):
            series[label] = [
                [t, float(v)]
                for t, v in result["values"]
                if cutoff - 60 <= t <= cutoff and math.isfinite(float(v))
            ]
    if not any(series.values()):
        return None
    return {
        "detail": "Checkout counters across all sandbox incidents over the last minute.",
        "series": series,
        "url": "http://127.0.0.1:13000/d/checkout",
    }


def logs(client, key, opened, cutoff):
    query = '{service="checkout"} |= "incident=' + str(key) + ' "'
    data = (
        client.get(
            LOKI + "/query_range",
            params=dict(
                query=query, start=int(opened * 1e9), end=int(cutoff * 1e9), limit=30
            ),
        )
        .raise_for_status()
        .json()
    )
    times = [
        int(t) / 1e9
        for stream in data["data"]["result"]
        for t, line in stream["values"]
        if re.fullmatch(
            rf"incident={key} payment.authorize timeout trace=[a-f0-9]{{32}}", line
        )
        and opened <= int(t) / 1e9 <= cutoff
    ]
    if times:
        return {
            "detail": f"{len(times)} batches with payment timeouts in this incident.",
            "at": max(times),
        }


def trace(client, trace_id, opened, cutoff):
    if not re.fullmatch("[a-f0-9]{32}", trace_id):
        return None
    data = client.get(f"{JAEGER}/api/traces/{trace_id}").raise_for_status().json()
    for result in data["data"]:
        if result["traceID"].zfill(32) != trace_id:
            continue
        for span in result["spans"]:
            at = span["startTime"] / 1e6
            tags = {t["key"]: t["value"] for t in span["tags"]}
            if (
                span["operationName"] == "payment.authorize"
                and opened <= at <= cutoff
                and tags.get("error.type") == "upstream_timeout"
                and (
                    tags.get("error") is True or tags.get("otel.status_code") == "ERROR"
                )
            ):
                return {
                    "detail": f"payment • upstream timeout on payment.authorize • trace {trace_id}",
                    "at": at,
                    "url": f"{JAEGER}/trace/{trace_id}",
                }


@timed_read
def capture(source, title, cutoff, read):
    item = dict(id=source, title=title, at=cutoff)
    try:
        values = read()
        if values:
            return {**item, **values, "status": "captured"}
        return dict(
            **item,
            status="empty",
            detail="No matching observations in the captured window.",
        )
    except (
        httpx.HTTPError,
        ValueError,
        KeyError,
        TypeError,
        AttributeError,
        psycopg.Error,
    ):
        return dict(
            **item, status="unavailable", detail=f"{title} unavailable or invalid."
        )


def collect(row, samples):
    opened = row["opened"]
    key = row["id"]
    cutoff = time.time()
    failure = next((s for s in samples if s["errors"]), None)
    repo = os.getenv("DEUCALION_GITHUB_REPO")
    with httpx.Client(timeout=3) as client, ThreadPoolExecutor(5) as pool:
        tasks = [
            pool.submit(capture, "postgres", "Postgres activity", cutoff, database),
            pool.submit(
                capture,
                "prometheus",
                "Prometheus counters",
                cutoff,
                lambda: metrics(client, cutoff),
            ),
            pool.submit(
                capture,
                "loki",
                "Loki logs",
                cutoff,
                lambda: logs(client, key, opened, cutoff),
            ),
            pool.submit(
                capture,
                "trace",
                "Payment authorization",
                cutoff,
                lambda: (
                    trace(client, failure["trace"], opened, cutoff) if failure else None
                ),
            ),
        ]
        if repo:
            github = pool.submit(
                github_changes, repo, opened, os.getenv("DEUCALION_GITHUB_TOKEN")
            )
        items = [task.result() for task in tasks]
        if repo:
            try:
                items.extend(github.result())
            except ValueError:
                items.append(
                    dict(
                        id="github",
                        title="GitHub",
                        at=cutoff,
                        status="unavailable",
                        detail="Invalid repository configuration.",
                    )
                )
    return items

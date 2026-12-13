import hashlib
import json
import os
import time
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb
from temporalio import activity

from access import authorized
from critic import proposed_target
from inference import Inference
from investigate import diagnose, snapshot
from knowledge import corpus, related
from planner import investigate_sources
from run_log import Timer, attempt, event, observed, record
from sandbox import connect, scoped
from telemetry import collect


def lock(db, key):
    return db.execute(
        "SELECT * FROM incident WHERE id=%s FOR UPDATE", (key,)
    ).fetchone()


def digest(payload):
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def reviewer():
    return os.getenv("REVIEWER_TOKEN", "local-reviewer")


def slack_authorized(actor):
    team = os.getenv("SLACK_TEAM_ID", "").strip()
    users = os.getenv("SLACK_REVIEWERS", "").split(",")
    return bool(team) and any(
        actor == f"slack:{team}:{user.strip()}" for user in users if user.strip()
    )


def allowed():
    return (
        os.getenv("ALLOW_SANDBOX_WRITES", "1") == "1"
        and not Path(".stop-writes").exists()
    )


@activity.defn
@observed
def investigate(key: int) -> str:
    timer = Timer()
    with connect() as db:
        row = lock(db, key)
        if row["report"]:
            return row["state"]
        samples = db.execute(
            "SELECT * FROM sample WHERE incident=%s ORDER BY observed LIMIT 10", (key,)
        ).fetchall()
        event(
            db,
            key,
            "samples",
            "captured" if samples else "empty",
            timer,
            batches=len(samples),
        )
    outage = row["scenario"] == "trace-outage"
    if outage:
        record(key, "trace", "unavailable", reason="Simulated payment trace outage")
        if attempt() == 1 and activity.in_activity():
            raise ConnectionError("Simulated payment trace outage")
    connected = (
        row["workspace"] == "local"
        and not outage
        and os.getenv("DEUCALION_CONNECTED") == "1"
    )
    snapshot_time = Timer()
    evidence = snapshot(row, samples, connected=connected or outage)
    if not connected and not outage:
        record(
            key,
            "fixtures",
            "captured",
            snapshot_time,
            sources=[item["id"] for item in evidence],
        )
    if connected:
        context = collect(row, samples)
        with connect() as db:
            for item in context:
                timing = item.pop("_timing", None)
                event(
                    db,
                    key,
                    item["id"],
                    item["status"],
                    timing,
                    reason=item["detail"] if item["status"] != "captured" else None,
                )
        evidence.extend(
            item
            for item in context
            if item["id"] == "trace" and item["status"] == "captured"
        )

    def log_call(at, provider, call):
        fields = call.copy()
        status = fields.pop("status")
        elapsed = fields.pop("latency_ms")
        record(key, "model", status, (at, elapsed), provider=provider, **fields)

    analysis = Timer()
    if row["workspace"] == "local" and os.getenv("DEUCALION_MODEL"):
        session = Inference(observer=log_call)
        try:
            report = investigate_sources(evidence, session)
        except Exception as exc:
            report = diagnose([])
            report.update(
                session.usage(),
                summary=f"Model unavailable ({type(exc).__name__}). Review source evidence.",
                evidence=evidence,
                strategy="model",
                latency_ms=analysis.elapsed(),
            )
    else:
        report = diagnose(evidence)
    if connected:
        report["context"] = context
    target = proposed_target(report)
    diagnosis_time = (analysis.at, analysis.elapsed())
    retrieval = Timer()
    try:
        with scoped(row["workspace"]) as reader:
            references = related(
                report, corpus(reader, row["workspace"], row["opened"])
            )
        result = "matched" if references else "empty"
    except (OSError, ValueError, psycopg.Error):
        references = []
        result = "unavailable"
    report["citations"] = references
    retrieval_time = (retrieval.at, retrieval.elapsed())
    proposal = None
    state = "Inconclusive"
    if target:
        created = time.time()
        proposal = dict(
            created=created,
            incident=key,
            version=row["version"],
            target=target,
            expected=True,
            value=False,
            expires=created + 900,
        )
        state = "Review"
    with connect() as db:
        current = lock(db, key)
        if current["report"]:
            return current["state"]
        event(
            db,
            key,
            "diagnosis",
            state,
            diagnosis_time,
            strategy=report["strategy"],
            cause=report["cause"],
            reads=report["reads"],
        )
        event(db, key, "retrieval", result, retrieval_time, passages=len(references))
        db.execute(
            "UPDATE incident SET state=%s,report=%s,proposal=%s WHERE id=%s",
            (state, Jsonb(report), Jsonb(proposal), key),
        )
    return state


def review_time(row):
    created = row["proposal"].get("created")
    if created is not None:
        return created, round(max(0, time.time() - created) * 1000, 3)


def decide(key, action, approve, actor, workspace="local"):
    with scoped(workspace) as db:
        row = lock(db, key)
        if (
            not row
            or row["state"] != "Review"
            or digest(row["proposal"]) != action
            or time.time() >= row["proposal"]["expires"]
        ):
            return False
        event(
            db,
            key,
            "approval",
            "approved" if approve else "rejected",
            review_time(row),
            channel="Slack" if actor.startswith("slack:") else "Dashboard",
        )
        decision = dict(action=action, approve=approve, reviewer=actor, at=time.time())
        db.execute(
            "UPDATE incident SET decision=%s,state=%s WHERE id=%s",
            (Jsonb(decision), "Approved" if approve else "Rejected", key),
        )
        return True


@activity.defn
@observed
def execute(key: int) -> str:
    timer = Timer()
    with connect() as db:
        row = lock(db, key)
        if row["state"] == "Review" and row["proposal"]["expires"] <= time.time():
            db.execute("UPDATE incident SET state='Expired' WHERE id=%s", (key,))
            event(db, key, "approval", "expired", review_time(row))
            return "Expired"
        if row["state"] != "Approved":
            return row["state"]
        p, d = row["proposal"], row["decision"]
        now = time.time()
        valid = (
            allowed()
            and d["approve"]
            and (
                (
                    (reviewer() and d["reviewer"] == digest(reviewer()))
                    or slack_authorized(d["reviewer"])
                )
                if row["workspace"] == "local"
                else authorized(row["workspace"], d["reviewer"])
            )
            and d["action"] == digest(p)
            and p["target"] == "payment.timeout"
            and p["expected"] is True
            and p["value"] is False
            and p["incident"] == key
            and p["version"] == row["version"]
            and row["fault"]
            and now < p["expires"]
        )
        if not valid:
            db.execute("UPDATE incident SET state='Blocked' WHERE id=%s", (key,))
            event(db, key, "execute", "blocked", timer)
            return "Blocked"
        event(db, key, "execute", "applied", timer, version=p["version"] + 1)
        db.execute("INSERT INTO receipts VALUES (%s,%s,%s)", (d["action"], key, now))
        db.execute(
            "UPDATE incident SET state='Verifying',fault=false,version=version+1,applied=%s WHERE id=%s",
            (now, key),
        )
        return "Verifying"


def health(windows):
    streak = 0
    for window in windows:
        streak = (
            streak + 1
            if window["total"] >= 50 and window["errors"] * 100 < window["total"]
            else 0
        )
        if streak == 2:
            return "Verified"
    return "Recovery unverified" if len(windows) >= 6 else "Verifying"


@activity.defn
@observed
def verify(key: int) -> str:
    timer = Timer()
    with connect() as db:
        row = lock(db, key)
        if row["state"] != "Verifying":
            return row["state"]
        windows = []
        for i in range(min(6, int((time.time() - row["applied"]) / 30))):
            start = row["applied"] + 30 * i
            windows.append(
                db.execute(
                    "SELECT coalesce(sum(total),0) AS total, coalesce(sum(errors),0) AS errors FROM sample WHERE incident=%s AND observed>=%s AND observed<%s",
                    (key, start, start + 30),
                ).fetchone()
            )
        state = health(windows)
        if windows != row["windows"]:
            event(db, key, "verify", state, timer, windows=len(windows), **windows[-1])
        db.execute(
            "UPDATE incident SET state=%s,windows=%s WHERE id=%s",
            (state, Jsonb(windows), key),
        )
        return state

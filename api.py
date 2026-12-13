import os
import secrets
import time
import uuid
from contextlib import asynccontextmanager
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field
from temporalio.client import Client
from temporalio.exceptions import WorkflowAlreadyStartedError

from access import LOCAL, Member, authorized, directory, identify
from critic import review as review_evidence
from knowledge import corpus, rank, resolve
from operations import decide, digest, reviewer
from run_log import Timer, event
from sandbox import initialize, scoped
from slack_review import router
from workflow import Investigation


@asynccontextmanager
async def lifespan(app):
    directory()
    initialize()
    app.state.client = await Client.connect("localhost:17233")
    yield


app = FastAPI(lifespan=lifespan)
app.include_router(router)


@app.middleware("http")
async def private_responses(request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "private, no-store"
    return response


def principal(authorization: str = Header("")):
    token = authorization[7:] if authorization.startswith("Bearer ") else ""
    try:
        member = identify(token, directory())
    except RuntimeError:
        raise HTTPException(503, detail="Workspace access unavailable") from None
    if member is None:
        raise HTTPException(401, detail="Workspace key required")
    return member


def human(member: Annotated[Member, Depends(principal)]):
    if member.role == "alerts":
        raise HTTPException(403, detail="Dashboard access required")
    return member


User = Annotated[Member, Depends(human)]


@app.get("/api/session")
def session(user: User):
    return dict(
        workspace=user.workspace,
        name=user.name,
        role=user.role,
        local=user == LOCAL,
        starts=user.starts,
        reviews=user.reviews,
        writes=user == LOCAL or authorized(user.workspace, user.actor),
    )


class Alert(BaseModel):
    fingerprint: str
    startsAt: str
    status: str = "firing"


class Delivery(BaseModel):
    alerts: list[Alert]


async def intake(delivery, scenario="checkout", user=LOCAL):
    keys = []
    for alert in delivery.alerts:
        if alert.status != "firing":
            continue
        timer = Timer()
        fingerprint = digest(
            ([user.workspace] if user != LOCAL else [])
            + [alert.fingerprint, alert.startsAt]
        )
        with scoped(user.workspace) as db:
            row = db.execute(
                """INSERT INTO incident(fingerprint,opened,scenario,workspace) VALUES (%s,%s,%s,%s)
            ON CONFLICT(fingerprint) DO UPDATE SET fingerprint=excluded.fingerprint RETURNING id,started""",
                (fingerprint, timer.at, scenario, user.workspace),
            ).fetchone()
        key = row["id"]
        if not row["started"]:
            try:
                await app.state.client.start_workflow(
                    Investigation.run,
                    key,
                    id=f"incident-{key}-{fingerprint}",
                    task_queue="deucalion",
                )
            except WorkflowAlreadyStartedError:
                pass
            with scoped(user.workspace) as db:
                if db.execute(
                    "UPDATE incident SET started=true WHERE id=%s AND NOT started",
                    (key,),
                ).rowcount:
                    event(db, key, "intake", "started", timer, scenario=scenario)
        keys.append(key)
    return keys


@app.post("/api/alerts")
async def alerts(
    body: Delivery,
    user: Annotated[Member, Depends(principal)],
    authorization: str = Header(""),
):
    if user != LOCAL:
        if user.role != "alerts":
            raise HTTPException(403, detail="Alert key required")
        return await intake(body, user=user)
    secret = os.getenv("ALERT_TOKEN", "local-alert")
    if not secret or not secrets.compare_digest(
        authorization.encode(), ("Bearer " + secret).encode()
    ):
        raise HTTPException(401)
    return await intake(body)


@app.post("/api/demo")
async def demo(user: User, scenario: Literal["checkout", "trace-outage"] = "checkout"):
    if not user.starts:
        raise HTTPException(403, detail="Responder access required")
    return (
        await intake(
            Delivery(
                alerts=[Alert(fingerprint=str(uuid.uuid4()), startsAt=str(time.time()))]
            ),
            scenario,
            user,
        )
    )[0]


@app.get("/api/incidents")
def incidents(user: User):
    with scoped(user.workspace) as db:
        return db.execute(
            "SELECT id,state,opened FROM incident WHERE started ORDER BY id DESC LIMIT 50"
        ).fetchall()


@app.get("/api/incidents/{key}")
def detail(key: int, user: User = LOCAL):
    with scoped(user.workspace) as db:
        row = db.execute(
            "SELECT id,opened,state,report,proposal,applied,windows,decision FROM incident WHERE id=%s",
            (key,),
        ).fetchone()
        if not row:
            raise HTTPException(404)
        if row["decision"]:
            row["decision"].pop("reviewer")
        report = row["report"]
        if report and "citations" in report:
            ids = report.pop("citations")
            report["references"] = (
                resolve(ids, corpus(db, user.workspace, row["opened"])) if ids else []
            )
            report["withdrawn"] = len(ids) - len(report["references"])
        if report and "hypotheses" not in report:
            analysis = review_evidence(report.copy())
            for field in ("hypotheses", "confidence", "critic"):
                report[field] = analysis[field]
        row["events"] = db.execute(
            """SELECT id,at,stage,status,attempt,duration_ms,fields
            FROM run_event WHERE incident=%s ORDER BY at,id""",
            (key,),
        ).fetchall()
        row["action"] = digest(row["proposal"])
        if row["applied"]:
            row["receipt"] = db.execute(
                "SELECT action,applied FROM receipts WHERE incident=%s", (key,)
            ).fetchone()
        row["series"] = db.execute(
            """SELECT floor((observed-%s)/5)::int AS bucket, sum(total) AS total,sum(errors) AS errors FROM sample WHERE incident=%s GROUP BY bucket ORDER BY bucket""",
            (row["opened"], key),
        ).fetchall()
        return row


class Decision(BaseModel):
    action: str
    approve: bool


@app.post("/api/incidents/{key}/decision")
def review(key: int, body: Decision, user: User, authorization: str = Header("")):
    if user == LOCAL:
        if not reviewer() or not secrets.compare_digest(
            authorization.encode(), ("Bearer " + reviewer()).encode()
        ):
            raise HTTPException(403, detail="Reviewer token required")
        actor = digest(reviewer())
    else:
        if not user.reviews or (
            body.approve and not authorized(user.workspace, user.actor)
        ):
            raise HTTPException(
                403, detail="Review permission or workspace writes disabled"
            )
        actor = user.actor
    if not decide(key, body.action, body.approve, actor, user.workspace):
        raise HTTPException(409, detail="Proposal changed or expired")
    return {"accepted": True}


@app.get("/api/replay")
def replay(user: User, split: Literal["dev", "challenge", "release", "all"] = "dev"):
    from replay import compare

    return compare(split=split)


@app.get("/api/costs")
def costs(user: User = LOCAL):
    with scoped(user.workspace) as db:
        rows = db.execute("""WITH recent AS (
            SELECT id FROM incident WHERE started ORDER BY id DESC LIMIT 50
        )
        SELECT fields->>'provider' AS provider, fields->>'model' AS model,
            count(*) AS calls, count(*) FILTER (WHERE status='failed') AS failures,
            count(*) FILTER (WHERE fields->>'cost' IS NULL) AS unpriced,
            sum((fields->>'cost')::float8) AS known_usd,
            avg(duration_ms) AS mean_ms
        FROM run_event JOIN recent ON recent.id=run_event.incident
        WHERE stage='model' GROUP BY 1,2 ORDER BY calls DESC,provider,model""").fetchall()
    return rows


class Search(BaseModel):
    query: str = Field(min_length=1, max_length=160)
    kind: Literal["all", "incident", "runbook", "code"] = "all"


@app.post("/api/knowledge")
def search(body: Search, user: User):
    with scoped(user.workspace) as db:
        docs = list(
            corpus(db, user.workspace, time.time(), user != LOCAL and user.reviews)
        )
    matches = rank(
        body.query, (doc for doc in docs if body.kind == "all" or doc.kind == body.kind)
    )
    return [doc.export() for doc in matches]


class Citation(BaseModel):
    citation: str = Field(pattern="^[0-9a-f]{64}$")
    text: str = Field(min_length=1, max_length=8192)


@app.post("/api/knowledge/verify")
def verify_passage(body: Citation, user: User):
    with scoped(user.workspace) as db:
        sources = corpus(
            db, user.workspace, time.time(), user != LOCAL and user.reviews
        )
        return {
            "matches": any(
                p.citation == body.citation and p.text == body.text for p in sources
            )
        }

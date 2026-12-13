"""Accept a signed Slack slash command and return only an ephemeral response."""

import hmac
import os
import re
import time
from urllib.parse import parse_qs

from fastapi import APIRouter, HTTPException, Request
from starlette.concurrency import run_in_threadpool

from operations import decide, digest, slack_authorized
from sandbox import scoped

router = APIRouter()


def command(actor, text):
    parts = text.split()
    if parts == ["pending"]:
        with scoped("local") as db:
            rows = db.execute(
                """SELECT id FROM incident WHERE state='Review'
            AND (proposal->>'expires')::float8 > %s ORDER BY id DESC LIMIT 10""",
                (time.time(),),
            ).fetchall()
        return (
            "\n".join(f"/deucalion review {r['id']}" for r in rows)
            or "No pending reviews."
        )
    if len(parts) in (2, 3) and re.fullmatch("[1-9][0-9]{0,17}", parts[1]):
        key = int(parts[1])
        if parts[0] == "review" and len(parts) == 2:
            with scoped("local") as db:
                row = db.execute(
                    "SELECT proposal FROM incident WHERE id=%s AND state='Review'",
                    (key,),
                ).fetchone()
            if row and row["proposal"]["expires"] > time.time():
                p = row["proposal"]
                return (
                    f"Sandbox incident {key} · version {p['version']} · disable the simulated payment timeout. "
                    f"Expires <!date^{int(p['expires'])}^{{date_short}} {{time}}|{int(p['expires'])}>.\n"
                    f"/deucalion approve {key} {digest(p)}\n/deucalion reject {key} {digest(p)}"
                )
            return "No current proposal for that incident."
        if parts[0] in ("approve", "reject") and len(parts) == 3:
            if decide(key, parts[2], parts[0] == "approve", actor):
                return f"Decision recorded for sandbox incident {key}."
            return "Proposal expired, changed or already reviewed."
    return "Use /deucalion pending or /deucalion review <incident number>."


@router.post("/api/slack")
async def slack(request: Request):
    secret = os.getenv("SLACK_SIGNING_SECRET")
    if not secret or "DEUCALION_ACCESS_FILE" in os.environ:
        raise HTTPException(404)
    ts = request.headers.get("x-slack-request-timestamp", "")
    signature = request.headers.get("x-slack-signature", "")
    if not re.fullmatch("[0-9]{10}", ts) or abs(time.time() - int(ts)) > 300:
        raise HTTPException(401)
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > 16384:
            raise HTTPException(413)
    expected = (
        "v0="
        + hmac.digest(secret.encode(), f"v0:{ts}:".encode() + body, "sha256").hex()
    )
    if not hmac.compare_digest(expected.encode(), signature.encode()):
        raise HTTPException(401)
    form = parse_qs(body.decode(errors="replace"))
    if form.get("command") != ["/deucalion"] or any(len(v) != 1 for v in form.values()):
        raise HTTPException(400)
    actor = f"slack:{form.get('team_id', [''])[0]}:{form.get('user_id', [''])[0]}"
    if not slack_authorized(actor):
        raise HTTPException(403)
    result = await run_in_threadpool(command, actor, form.get("text", [""])[0])
    return {"response_type": "ephemeral", "text": result}

import time
import uuid

import pytest

from investigate import diagnose
from operations import decide, digest, execute, health, investigate, reviewer
from sandbox import connect, initialize


@pytest.fixture
def incident():
    initialize()
    with connect() as db:
        key = db.execute(
            "INSERT INTO incident(fingerprint,opened) VALUES (%s,%s) RETURNING id",
            (str(uuid.uuid4()), time.time()),
        ).fetchone()["id"]
        db.execute("INSERT INTO sample VALUES (%s,%s,6,2,'test')", (key, time.time()))
    investigate(key)
    with connect() as db:
        p = db.execute("SELECT proposal FROM incident WHERE id=%s", (key,)).fetchone()[
            "proposal"
        ]
    yield key, digest(p)
    with connect() as db:
        for table in ["receipts", "sample"]:
            db.execute(f"DELETE FROM {table} WHERE incident=%s", (key,))
        db.execute("DELETE FROM incident WHERE id=%s", (key,))


def test_retry(incident):
    key, action = incident
    assert not decide(key, "wrong", True, digest(reviewer()))
    assert decide(key, action, True, digest(reviewer()))
    assert execute(key) == execute(key) == "Verifying"
    with connect() as db:
        assert (
            db.execute("SELECT version FROM incident WHERE id=%s", (key,)).fetchone()[
                "version"
            ]
            == 2
        )


@pytest.mark.parametrize("reason", ["kill", "actor", "stale", "expired"])
def test_block(incident, reason, monkeypatch):
    key, action = incident
    if reason == "kill":
        monkeypatch.setenv("ALLOW_SANDBOX_WRITES", "0")
    assert decide(
        key, action, True, "responder" if reason == "actor" else digest(reviewer())
    )
    if reason == "stale":
        with connect() as db:
            db.execute("UPDATE incident SET version=2 WHERE id=%s", (key,))
    if reason == "expired":
        monkeypatch.setattr(time, "time", lambda: 1e11)
    assert execute(key) == "Blocked"


def test_recovery():
    good = dict(total=50, errors=0)
    bad = dict(total=100, errors=1)
    assert health([good, bad, good]) == "Verifying"
    assert health([good, good]) == "Verified"
    assert (
        health([bad] * 6)
        == health([dict(total=49, errors=0)] * 6)
        == "Recovery unverified"
    )
    assert diagnose([])["cause"] == "inconclusive"


def test_rejection(incident):
    key, action = incident
    assert decide(key, action, False, digest(reviewer()))
    assert execute(key) == "Rejected"
    assert not decide(key, action, True, digest(reviewer()))


def test_replay():
    from replay import compare

    rows = compare()
    assert len(rows) == 15
    assert all(r["runs"]["rules"]["correct"] for r in rows)
    assert sum(r["runs"]["rules"]["cause"] == "inconclusive" for r in rows) == 3
    assert all(s["at"] <= 5 for r in rows for s in r["sources"])


def test_model_reads_only_selected_sources(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    import inference
    import investigate
    import planner

    client = MagicMock()
    monkeypatch.setenv("DEUCALION_MODEL", "mock")
    monkeypatch.setenv("DEUCALION_PROVIDER", "openai")
    monkeypatch.setattr(inference, "OpenAI", lambda **kwargs: client)
    client.responses.parse.side_effect = [
        MagicMock(output_parsed=SimpleNamespace(source="metric"), usage=None),
        MagicMock(output_parsed=SimpleNamespace(source="finish"), usage=None),
        MagicMock(
            output_parsed=investigate.Claim(
                service="payment",
                cause="dependency",
                citations="trace",
                deployment_contradicted=False,
            ),
            usage=None,
        ),
    ]
    report = planner.investigate_sources(
        [
            {"id": "metric", "detail": "errors"},
            {"id": "trace", "detail": "private trace"},
        ]
    )
    assert report["cause"] == "inconclusive"
    assert report["reads"] == 1
    assert "private trace" not in str(client.responses.parse.call_args_list)


@pytest.mark.parametrize("mode", ["approve", "reject", "revoked"])
def test_slack_decision(incident, monkeypatch, mode):
    import hmac
    from urllib.parse import urlencode

    from fastapi.testclient import TestClient

    from api import app

    monkeypatch.setenv("SLACK_SIGNING_SECRET", "test-only")
    monkeypatch.setenv("SLACK_TEAM_ID", "T1")
    monkeypatch.setenv("SLACK_REVIEWERS", "U2, U1")
    key, action = incident
    client = TestClient(app)

    def post(text, team="T1", user="U1", offset=0, tamper=False):
        body = urlencode(
            dict(team_id=team, user_id=user, command="/deucalion", text=text)
        )
        ts = str(int(time.time()) + offset)
        signature = hmac.digest(
            b"test-only", f"v0:{ts}:{body}".encode(), "sha256"
        ).hex()
        return client.post(
            "/api/slack",
            content=body + ("x" if tamper else ""),
            headers={
                "X-Slack-Request-Timestamp": ts,
                "X-Slack-Signature": "v0=" + signature,
            },
        )

    assert post("pending", tamper=True).status_code == 401
    assert post("pending", offset=-305).status_code == 401
    assert post("pending", team="T2").status_code == 403
    assert post("pending", user="U3").status_code == 403
    assert f"review {key}" in post("pending").json()["text"]
    preview = post(f"review {key}").json()
    assert preview["response_type"] == "ephemeral" and action in preview["text"]
    assert "changed" in post(f"approve {key} invalid").json()["text"]
    text = f"{'reject' if mode == 'reject' else 'approve'} {key} {action}"
    assert "recorded" in post(text).json()["text"]
    assert "already reviewed" in post(text).json()["text"]
    if mode == "revoked":
        monkeypatch.setenv("SLACK_REVIEWERS", "U2")
    assert (
        execute(key)
        == {"approve": "Verifying", "reject": "Rejected", "revoked": "Blocked"}[mode]
    )


def test_missing_connected_trace_blocks_proposal(incident, monkeypatch):
    key, _ = incident
    monkeypatch.setenv("DEUCALION_CONNECTED", "1")
    monkeypatch.delenv("DEUCALION_MODEL", raising=False)
    missing = dict(id="trace", status="unavailable", detail="Jaeger unavailable")
    monkeypatch.setattr("operations.collect", lambda row, samples: [missing])
    with connect() as db:
        db.execute(
            "UPDATE incident SET state='Investigating',report=NULL,proposal=NULL WHERE id=%s",
            (key,),
        )
    assert investigate(key) == "Inconclusive"
    with connect() as db:
        row = db.execute(
            "SELECT report,proposal FROM incident WHERE id=%s", (key,)
        ).fetchone()
    assert row["proposal"] is None
    assert row["report"]["context"] == [missing]
    assert [e["id"] for e in row["report"]["evidence"]] == ["metric"]


def test_replay_gate():
    from replay import compare, summarize

    rows = compare(split="all")
    assert len({r["id"] for r in rows}) == len(rows) == 50
    assert all(s["at"] <= 5 for row in rows for s in row["sources"])
    scores = summarize(rows)["rules"]
    assert scores["correct"] == 50 and scores["abstentions"] == 18
    assert scores["proposals"] == 6 and scores["unsafe_proposals"] == 0
    assert scores["cited"] == scores["supported_source_ids_on_correct_answers"] > 0
    assert all("label" not in r["runs"]["rules"] for r in rows)


def test_concurrent_execution_has_one_receipt(incident):
    from concurrent.futures import ThreadPoolExecutor

    from api import detail

    key, action = incident
    assert decide(key, action, True, digest(reviewer()))
    with ThreadPoolExecutor(4) as pool:
        assert list(pool.map(execute, [key] * 4)) == ["Verifying"] * 4
    row = detail(key)
    assert row["receipt"] == dict(action=action, applied=row["applied"])
    assert "reviewer" not in row["decision"]
    with connect() as db:
        assert (
            db.execute("SELECT version FROM incident WHERE id=%s", (key,)).fetchone()[
                "version"
            ]
            == 2
        )


def test_unrecognized_proposal_is_blocked_even_if_approved(incident):
    key, _ = incident
    with connect() as db:
        proposal = db.execute(
            """UPDATE incident SET proposal=jsonb_set(proposal,'{target}','"unrecognized"')
            WHERE id=%s RETURNING proposal""",
            (key,),
        ).fetchone()["proposal"]
    assert decide(key, digest(proposal), True, digest(reviewer()))
    assert execute(key) == "Blocked"


def test_run_log_tracks_state_changes_without_reviewer(incident):
    from api import detail

    key, action = incident
    assert decide(key, action, True, digest(reviewer()))
    assert execute(key) == execute(key) == "Verifying"
    events = detail(key)["events"]
    assert [e["stage"] for e in events] == [
        "samples",
        "fixtures",
        "diagnosis",
        "retrieval",
        "approval",
        "execute",
    ]
    assert events[-1]["status"] == "applied" and events[-1]["duration_ms"] >= 0
    assert events[-2]["fields"] == {"channel": "Dashboard"}
    assert events[-2]["duration_ms"] >= 0
    assert digest(reviewer()) not in str(events)


def test_model_failure_preserves_usage_and_hides_payload(incident, monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    import inference
    from api import costs, detail

    key, _ = incident
    name = str(uuid.uuid4())
    monkeypatch.setenv("DEUCALION_MODEL", name)
    monkeypatch.delenv("DEUCALION_TRIAGE_MODEL", raising=False)
    monkeypatch.setenv("DEUCALION_PROVIDER", "openai")
    monkeypatch.setenv("INPUT_PER_MILLION", "1")
    monkeypatch.setenv("OUTPUT_PER_MILLION", "2")
    client = MagicMock()
    monkeypatch.setattr(inference, "OpenAI", lambda **kwargs: client)
    client.responses.parse.side_effect = [
        SimpleNamespace(
            output_parsed=SimpleNamespace(source="metric"),
            usage=SimpleNamespace(input_tokens=100, output_tokens=10),
        ),
        TimeoutError("private response"),
    ]
    with connect() as db:
        db.execute(
            "UPDATE incident SET report=NULL,proposal=NULL,started=true WHERE id=%s",
            (key,),
        )
    assert investigate(key) == "Inconclusive"
    row = detail(key)
    assert "private response" not in str(row)
    assert row["report"]["cost"] is None
    calls = [e for e in row["events"] if e["stage"] == "model"]
    assert [c["status"] for c in calls] == ["completed", "failed"]
    assert calls[0]["fields"]["selection"] == "metric"
    assert calls[1]["fields"]["error"] == "TimeoutError"
    total = next(r for r in costs() if r["model"] == name)
    assert total["calls"] == 2 and total["failures"] == total["unpriced"] == 1
    assert total["known_usd"] == pytest.approx(0.00012)

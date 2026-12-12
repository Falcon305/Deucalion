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

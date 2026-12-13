import time
import uuid

import psycopg
import pytest

from sandbox import connect, initialize, scoped


def test_row_policies():
    initialize()
    with scoped("north") as db:
        key = db.execute(
            "INSERT INTO incident(workspace,fingerprint,opened) VALUES ('north',%s,%s) RETURNING id",
            (str(uuid.uuid4()), time.time()),
        ).fetchone()["id"]
    try:
        with connect() as db:
            db.execute("INSERT INTO sample VALUES (%s,1,6,2,'trace')", (key,))
            db.execute(
                "INSERT INTO receipts VALUES (%s,%s,1)", (str(uuid.uuid4()), key)
            )
            db.execute(
                "INSERT INTO run_event(incident,stage,status,attempt,at,fields) VALUES (%s,'test','ok',1,1,'{}')",
                (key,),
            )
        for workspace in ("north", "south", "local"):
            with scoped(workspace) as db:
                for table in ("incident", "sample", "receipts", "run_event"):
                    col = "id" if table == "incident" else "incident"
                    assert bool(
                        db.execute(
                            f"SELECT * FROM {table} WHERE {col}=%s", (key,)
                        ).fetchall()
                    ) == (workspace == "north")
                if workspace != "north":
                    assert not db.execute(
                        "UPDATE incident SET state='Rejected' WHERE id=%s", (key,)
                    ).rowcount
        with pytest.raises(psycopg.errors.InsufficientPrivilege), scoped("south") as db:
            db.execute("INSERT INTO incident(workspace,opened) VALUES ('north',1)")
        with pytest.raises(psycopg.errors.InsufficientPrivilege), scoped("north") as db:
            db.execute("UPDATE incident SET fault=false WHERE id=%s", (key,))
    finally:
        with connect() as db:
            for table in ("sample", "receipts"):
                db.execute(f"DELETE FROM {table} WHERE incident=%s", (key,))
            db.execute("DELETE FROM incident WHERE id=%s", (key,))


def test_credentials_and_role_revocation(monkeypatch, tmp_path):
    from access import Directory, Member, authorized, directory, hashed, identify

    path = tmp_path / "access.json"
    monkeypatch.setenv("DEUCALION_ACCESS_FILE", str(path))
    with pytest.raises(RuntimeError):
        directory()
    member = Member(
        workspace="north", role="admin", name="alex", token_hash=hashed("test-key")
    )
    config = Directory(members=[member])
    path.write_text(config.model_dump_json())
    assert identify("test-key", directory()) == member
    assert identify("wrong", directory()) is None
    assert not authorized("north", member.actor)
    config.writes = ["north"]
    path.write_text(config.model_dump_json())
    assert authorized("north", member.actor)
    assert not authorized("south", member.actor)
    config.members = [member.model_copy(update={"role": "viewer"})]
    path.write_text(config.model_dump_json())
    assert not authorized("north", member.actor)
    with pytest.raises(ValueError):
        Directory(members=[member, member])


def test_access_boundaries(tmp_path, monkeypatch):
    from unittest.mock import AsyncMock

    from fastapi.testclient import TestClient

    from access import Directory, Member, hashed
    from api import app
    from diagnostics import evidence
    from operations import execute, investigate
    from run_log import event

    initialize()
    path = tmp_path / "members.json"
    monkeypatch.setenv("DEUCALION_ACCESS_FILE", str(path))
    monkeypatch.setattr(app.state, "client", AsyncMock(), raising=False)
    members = [
        Member(workspace=space, name=role, role=role, token_hash=hashed(space + role))
        for space in ("north", "south")
        for role in ("alerts", "viewer", "responder", "admin", "owner")
    ]
    config = Directory(members=members)
    path.write_text(config.model_dump_json())
    client = TestClient(app)

    def auth(key):
        return {"Authorization": "Bearer " + key}

    monkeypatch.setenv("DEUCALION_RUNBOOKS", str(tmp_path))
    folder = tmp_path / "north" / "reviewers"
    folder.mkdir(parents=True)
    (folder / "note.md").write_text("Restricted kestrel")

    def search(key):
        return client.post(
            "/api/knowledge", headers=auth(key), json={"query": "kestrel"}
        )

    assert search("northalerts").status_code == 403
    hit = search("northadmin").json()[0]
    assert hit["text"] == "Restricted kestrel"

    def verify(token, quote):
        return client.post(
            "/api/knowledge/verify",
            headers=auth(token),
            json={"text": quote, "citation": hit["citation"]},
        ).json()["matches"]

    assert verify("northadmin", hit["text"])
    assert not verify("northadmin", "Altered kestrel")
    assert not verify("northviewer", hit["text"])
    assert not verify("southadmin", hit["text"])
    assert search("northviewer").json() == search("southowner").json() == []
    for url in ("session", "incidents", "costs", "replay"):
        assert client.get("/api/" + url).status_code == 401
        assert client.get("/api/" + url, headers=auth("northalerts")).status_code == 403
    assert client.post("/api/demo", headers=auth("northviewer")).status_code == 403
    assert client.post("/api/demo", headers=auth("local-reviewer")).status_code == 401
    assert client.post("/api/slack").status_code == 404
    alert = {"alerts": [{"fingerprint": str(uuid.uuid4()), "startsAt": "now"}]}
    assert (
        client.post("/api/alerts", json=alert, headers=auth("northadmin")).status_code
        == 403
    )
    keys = []
    try:
        for space in ("north", "south"):

            def deliver():
                return client.post(
                    "/api/alerts", json=alert, headers=auth(space + "alerts")
                ).json()

            key = deliver()[0]
            keys.append(key)
            assert deliver() == [key]
            assert (
                client.get("/api/incidents", headers=auth(space + "viewer")).json()[0][
                    "id"
                ]
                == key
            )
        key, other = keys
        assert key != other
        with connect() as db:
            db.execute(
                "INSERT INTO sample VALUES (%s,%s,6,2,'test')", (key, time.time())
            )
            event(
                db, key, "model", "completed", provider="test", model="private", cost=0
            )
        assert investigate(key) == "Review"
        url = f"/api/incidents/{key}"
        assert client.get(url, headers=auth("southowner")).status_code == 404
        assert client.get("/api/costs", headers=auth("southviewer")).json() == []
        assert (
            client.get("/api/costs", headers=auth("northviewer")).json()[0]["model"]
            == "private"
        )
        monkeypatch.setenv("DEUCALION_MCP_KEY", "southviewer")
        assert "error" in evidence(key, "metric")
        monkeypatch.setenv("DEUCALION_MCP_KEY", "northviewer")
        assert evidence(key, "metric")["id"] == "metric"
        row = client.get(url, headers=auth("northviewer")).json()

        def approve(token):
            return client.post(
                url + "/decision",
                json=dict(approve=True, action=row["action"]),
                headers=auth(token),
            ).status_code

        assert approve("northowner") == 403
        config.writes = ["north", "south"]
        path.write_text(config.model_dump_json())
        assert approve("southowner") == 409
        assert approve("northresponder") == approve("northviewer") == 403
        assert approve("northadmin") == 200
        config.writes = []
        path.write_text(config.model_dump_json())
        assert execute(key) == "Blocked"
        path.unlink()
        assert client.get(url, headers=auth("northowner")).status_code == 503
    finally:
        with connect() as db:
            db.execute("DELETE FROM sample WHERE incident=ANY(%s)", (keys,))
            db.execute("DELETE FROM incident WHERE id=ANY(%s)", (keys,))

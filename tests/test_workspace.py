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

"""Exercise a lost activity acknowledgement on a private Temporal queue."""

import asyncio
import os
import sys
import time
from uuid import uuid4

from temporalio import activity
from temporalio.client import Client

from operations import decide, digest, execute, reviewer
from sandbox import checkout, connect, initialize
from worker import main
from workflow import Investigation


@activity.defn(name="execute")
def interrupted(key: int) -> str:
    result = execute(key)
    if result == "Verifying":
        # The transaction is durable, but Temporal has not seen the result.
        os._exit(71)
    return result


async def worker(queue, mode):
    return await asyncio.create_subprocess_exec(sys.executable, __file__, mode, queue)


def read(key):
    with connect() as db:
        return db.execute("SELECT * FROM incident WHERE id=%s", (key,)).fetchone()


async def check():
    initialize()
    client = await Client.connect("localhost:17233")
    queue = f"crash-check-{uuid4()}"
    with connect() as db:
        key = db.execute(
            "INSERT INTO incident(fingerprint,opened) VALUES (%s,%s) RETURNING id",
            (queue, time.time()),
        ).fetchone()["id"]
    proc = None
    handle = None
    try:
        proc = await worker(queue, "interrupt")
        handle = await client.start_workflow(
            Investigation.run, key, id=queue, task_queue=queue
        )
        async with asyncio.timeout(140):
            while True:
                row = read(key)
                if row["state"] == "Review":
                    action = digest(row["proposal"])
                    if not decide(key, action, True, digest(reviewer())):
                        raise RuntimeError("Test proposal unavailable")
                    break
                if row["state"] != "Investigating":
                    raise RuntimeError(row["state"])
                sample(key)
                await asyncio.sleep(1)
            if await proc.wait() != 71:
                raise RuntimeError("Worker did not exit at the commit boundary")
            committed = read(key)
            print("Worker exited after commit. Restarting on", queue, flush=True)
            proc = await worker(queue, "resume")
            while read(key)["state"] == "Verifying":
                sample(key)
                await asyncio.sleep(1)
            result = await handle.result()
            row = read(key)
            with connect() as db:
                retries = db.execute(
                    """SELECT attempt FROM run_event
                     WHERE incident=%s AND stage='execute' AND status='retry'""",
                    (key,),
                ).fetchall()
                receipts = db.execute(
                    "SELECT action,applied FROM receipts WHERE incident=%s", (key,)
                ).fetchall()
            if not (
                result == row["state"] == "Verified"
                and any(r["attempt"] >= 2 for r in retries)
                and row["version"] == 2
                and not row["fault"]
                and committed["applied"] == row["applied"]
                and receipts == [dict(action=action, applied=row["applied"])]
            ):
                raise AssertionError(
                    "Expected verified recovery with one unchanged receipt"
                )
            print("Verified one application and one receipt.", row["windows"])
    finally:
        if proc and proc.returncode is None:
            proc.terminate()
            await proc.wait()
        if handle and not (await handle.describe()).close_time:
            await handle.terminate(reason="Crash check cleanup")
        with connect() as db:
            db.execute("DELETE FROM receipts WHERE incident=%s", (key,))
            db.execute("DELETE FROM sample WHERE incident=%s", (key,))
            db.execute("DELETE FROM incident WHERE id=%s", (key,))


def sample(key):
    with connect() as db:
        fault = db.execute(
            "SELECT fault FROM incident WHERE id=%s FOR SHARE", (key,)
        ).fetchone()["fault"]
        batch = [checkout(fault, i) for i in range(6)]
        db.execute(
            "INSERT INTO sample VALUES (%s,%s,6,%s,%s)",
            (key, time.time(), sum(e for e, _ in batch), batch[0][1]),
        )


if __name__ == "__main__":
    if len(sys.argv) == 1:
        asyncio.run(check())
    elif len(sys.argv) == 3 and sys.argv[2].startswith("crash-check-"):
        asyncio.run(
            main(sys.argv[2], interrupted if sys.argv[1] == "interrupt" else execute)
        )

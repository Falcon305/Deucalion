"""Durable incident observations. Never store prompts, response bodies or exception text."""

import time
from functools import wraps

from psycopg.types.json import Jsonb
from temporalio import activity

from sandbox import connect


def attempt():
    return activity.info().attempt if activity.in_activity() else 1


class Timer:
    def __init__(self):
        self.at = time.time()
        self.start = time.monotonic()

    def elapsed(self):
        return round((time.monotonic() - self.start) * 1000, 3)


def event(db, key, stage, status, timer=None, **fields):
    at, elapsed = (
        timer
        if isinstance(timer, tuple)
        else (timer.at, timer.elapsed())
        if timer
        else (time.time(), None)
    )
    db.execute(
        """INSERT INTO run_event(incident,at,stage,status,attempt,duration_ms,fields)
        VALUES (%s,%s,%s,%s,%s,%s,%s)""",
        (key, at, stage, status, attempt(), elapsed, Jsonb(fields)),
    )


def record(key, stage, status, timer=None, **fields):
    if isinstance(timer, Timer):
        timer = (timer.at, timer.elapsed())
    with connect() as db:
        event(db, key, stage, status, timer, **fields)


def observed(fn):
    @wraps(fn)
    def wrapper(key: int) -> str:
        timer = Timer()
        if attempt() > 1:
            record(key, fn.__name__, "retry")
        try:
            return fn(key)
        except Exception as exc:
            record(key, fn.__name__, "failed", timer, error=type(exc).__name__)
            raise

    return wrapper


def timed_read(fn):
    """Keep collection timing separate from the evidence timestamp."""

    @wraps(fn)
    def wrapper(*args, **kwargs):
        timer = Timer()
        item = fn(*args, **kwargs)
        item["_timing"] = (timer.at, timer.elapsed())
        return item

    return wrapper

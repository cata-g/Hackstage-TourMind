"""Job queue on the `jobs` table (00 §7: no Redis).

Producers call `enqueue` / `aenqueue` inside their own transaction. Workers claim jobs with
`SELECT ... FOR UPDATE SKIP LOCKED`, so a job runs on exactly one worker. A failed job is retried
once (`attempts <= MAX_ATTEMPTS`), then stays `failed` with the error visible to the tour manager.
"""
import json
import logging
import time
import traceback
from dataclasses import dataclass
from typing import Callable, Iterable

import psycopg
from psycopg.types.json import Jsonb

from .events import apublish, publish

MAX_ATTEMPTS = 2

log = logging.getLogger("tourmind.jobs")


@dataclass(frozen=True)
class Job:
    id: str
    kind: str
    payload: dict
    concert_id: str | None
    attempts: int


Handler = Callable[[Job], None]
HANDLERS: dict[str, Handler] = {}


def register(kind: str) -> Callable[[Handler], Handler]:
    def decorator(fn: Handler) -> Handler:
        HANDLERS[kind] = fn
        return fn
    return decorator


_INSERT = """
INSERT INTO jobs (kind, payload, concert_id, status, attempts)
VALUES (%s, %s, %s, 'queued', 0)
RETURNING id"""

_CLAIM = """
UPDATE jobs SET status = 'running', attempts = attempts + 1, started_at = now(), finished_at = NULL
WHERE id = (
    SELECT id FROM jobs
    WHERE status = 'queued' AND kind = ANY(%s)
    ORDER BY created_at
    FOR UPDATE SKIP LOCKED
    LIMIT 1)
RETURNING id, kind, payload, concert_id, attempts"""

_FINISH = """
UPDATE jobs SET status = %s, error = %s,
    finished_at = CASE WHEN %s IN ('done', 'failed') THEN now() END
WHERE id = %s"""


def _log(event: str, **data) -> None:
    log.info(json.dumps({"event": event, **data}, default=str))


def _event(job_id, kind, status, concert_id, **extra) -> dict:
    return {"id": str(job_id), "kind": kind, "status": status,
            "concert_id": str(concert_id) if concert_id else None, **extra}


def enqueue(conn: psycopg.Connection, kind: str, payload: dict | None = None, concert_id=None) -> str:
    job_id = conn.execute(_INSERT, (kind, Jsonb(payload or {}), concert_id)).fetchone()[0]
    publish(conn, "job", **_event(job_id, kind, "queued", concert_id))
    return str(job_id)


async def aenqueue(aconn: psycopg.AsyncConnection, kind: str, payload: dict | None = None, concert_id=None) -> str:
    cur = await aconn.execute(_INSERT, (kind, Jsonb(payload or {}), concert_id))
    job_id = (await cur.fetchone())[0]
    await apublish(aconn, "job", **_event(job_id, kind, "queued", concert_id))
    return str(job_id)


def claim(conn: psycopg.Connection, kinds: Iterable[str]) -> Job | None:
    with conn.transaction():
        row = conn.execute(_CLAIM, (list(kinds),)).fetchone()
        if row is None:
            return None
        job = Job(id=str(row[0]), kind=row[1], payload=row[2] or {},
                  concert_id=str(row[3]) if row[3] else None, attempts=row[4])
        publish(conn, "job", **_event(job.id, job.kind, "running", job.concert_id, attempts=job.attempts))
    return job


def finish(conn: psycopg.Connection, job: Job, error: str | None = None) -> str:
    if error is None:
        status = "done"
    elif job.attempts < MAX_ATTEMPTS:
        status = "queued"
    else:
        status = "failed"
    with conn.transaction():
        conn.execute(_FINISH, (status, error, status, job.id))
        publish(conn, "job", **_event(job.id, job.kind, status, job.concert_id, attempts=job.attempts, error=error))
    return status


def run_once(conn: psycopg.Connection, handlers: dict[str, Handler] | None = None) -> bool:
    """Claims and runs one job. Returns False when there was nothing to do."""
    handlers = HANDLERS if handlers is None else handlers
    if not handlers:
        return False
    job = claim(conn, handlers)
    if job is None:
        return False
    started = time.monotonic()
    error = None
    try:
        handlers[job.kind](job)
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
        _log("job_error", id=job.id, kind=job.kind, attempts=job.attempts, traceback=traceback.format_exc())
    status = finish(conn, job, error)
    _log(f"job_{status}", id=job.id, kind=job.kind, attempts=job.attempts,
         duration_ms=round((time.monotonic() - started) * 1000), error=error)
    return True


def run_forever(conninfo: str, handlers: dict[str, Handler] | None = None, poll_interval: float = 0.5,
                should_stop: Callable[[], bool] = lambda: False) -> None:
    while not should_stop():
        try:
            with psycopg.connect(conninfo, autocommit=True) as conn:
                _log("worker_connected", kinds=sorted(HANDLERS if handlers is None else handlers))
                while not should_stop():
                    if not run_once(conn, handlers):
                        time.sleep(poll_interval)
        except psycopg.OperationalError as exc:
            _log("worker_db_unavailable", error=str(exc))
            time.sleep(2)

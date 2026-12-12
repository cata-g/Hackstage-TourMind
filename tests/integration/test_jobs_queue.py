"""#4: the jobs queue (00 §7, §11)."""
import threading
import time

import psycopg
import pytest
from tourmind_common import jobs

from tests.support.db import db_url  # noqa: F401  (fixture)

pytestmark = pytest.mark.integration


def _row(url, job_id):
    with psycopg.connect(url) as conn:
        return conn.execute("SELECT status, attempts, error, finished_at FROM jobs WHERE id = %s",
                            (job_id,)).fetchone()


def test_each_job_claimed_exactly_once_by_two_workers(db_url):
    with psycopg.connect(db_url, autocommit=True) as conn:
        ids = [jobs.enqueue(conn, "analyze_song", {"n": i}) for i in range(20)]

    seen, lock = [], threading.Lock()

    def handler(job):
        time.sleep(0.01)
        with lock:
            seen.append(job.id)

    def work():
        with psycopg.connect(db_url, autocommit=True) as conn:
            while jobs.run_once(conn, {"analyze_song": handler}):
                pass

    workers = [threading.Thread(target=work) for _ in range(2)]
    for w in workers:
        w.start()
    for w in workers:
        w.join(30)

    assert sorted(seen) == sorted(ids)
    assert all(_row(db_url, i)[0] == "done" for i in ids)


def test_failed_job_is_retried_once_then_failed(db_url):
    def boom(job):
        raise RuntimeError("ffmpeg crashed")

    handlers = {"ingest_media": boom}
    with psycopg.connect(db_url, autocommit=True) as conn:
        job_id = jobs.enqueue(conn, "ingest_media", {"media_id": "m1"})

        assert jobs.run_once(conn, handlers)
        status, attempts, error, finished_at = _row(db_url, job_id)
        assert (status, attempts, finished_at) == ("queued", 1, None)
        assert error == "RuntimeError: ffmpeg crashed"

        assert jobs.run_once(conn, handlers)
        status, attempts, error, finished_at = _row(db_url, job_id)
        assert (status, attempts) == ("failed", 2)
        assert error == "RuntimeError: ffmpeg crashed"
        assert finished_at is not None

        assert not jobs.run_once(conn, handlers)


def test_worker_ignores_kinds_it_has_no_handler_for(db_url):
    with psycopg.connect(db_url, autocommit=True) as conn:
        job_id = jobs.enqueue(conn, "rider_audit", {})
        assert not jobs.run_once(conn, {"montage_fan": lambda job: None})
    assert _row(db_url, job_id)[0] == "queued"

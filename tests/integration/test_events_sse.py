"""#4: `GET /api/events` streams job status changes within 2 s (00 §11, TMI-12)."""
import json
import time

import httpx
import psycopg
import pytest
from tourmind_common import jobs

from tests.support.api import api_url  # noqa: F401  (fixture)
from tests.support.db import db_url, make_concert  # noqa: F401  (fixture)

pytestmark = pytest.mark.integration


def _events(lines):
    for line in lines:
        if line.startswith("data:"):
            yield json.loads(line[len("data:"):])


def test_sse_streams_job_status_changes_for_the_concert(db_url, api_url):
    with psycopg.connect(db_url, autocommit=True) as conn:
        concert, other = make_concert(conn), make_concert(conn)
    with httpx.Client(timeout=5) as client, \
            client.stream("GET", f"{api_url}/api/events", params={"concert_id": concert}) as resp:
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("text/event-stream")
        lines = resp.iter_lines()
        assert next(lines) == ": connected"

        with psycopg.connect(db_url, autocommit=True) as conn:
            jobs.enqueue(conn, "analyze_song", {}, concert_id=other)  # filtered out
            changed_at = time.monotonic()
            job_id = jobs.enqueue(conn, "analyze_song", {}, concert_id=concert)
            jobs.run_once(conn, {"analyze_song": lambda job: None})  # claims the oldest: the other concert's
            jobs.run_once(conn, {"analyze_song": lambda job: None})

        events = _events(lines)
        first = next(events)
        assert time.monotonic() - changed_at < 2
        assert (first["type"], first["id"], first["status"]) == ("job", job_id, "queued")
        assert [next(events)["status"], next(events)["status"]] == ["running", "done"]


def test_fan_token_filter_is_not_wired_yet(api_url):
    assert httpx.get(f"{api_url}/api/events", params={"fan_token": "x"}).status_code == 501

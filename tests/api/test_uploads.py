"""#19: presigned uploads, limits, completion and concert upload settings (T10 §2, T01 TC-ROL-08).

Covers TC-TMI-04, TC-TMI-05, TC-TMI-07 (limits and source; the 6-minute clip passing ingest without `too_long` is
tested by TC-TMI-12 on pro media), TC-TMI-26 and TC-ROL-08 (presign part). TC-TMI-03 and 06 are browser/ingest tests.
"""
from __future__ import annotations

import hashlib
import io
import uuid
from datetime import datetime, timezone

import httpx
import psycopg
import pytest
from minio import Minio

from app import storage
from app.config import Settings
from tests.support.api import api_url  # noqa: F401  (fixture)
from tests.support.db import db_url, make_concert  # noqa: F401  (fixture)
from tests.support.session import member_headers

pytestmark = pytest.mark.integration

MB, GB = 1024 * 1024, 1024 * 1024 * 1024


@pytest.fixture(scope="module")
def world(db_url):
    with psycopg.connect(db_url, autocommit=True) as conn:
        cid = make_concert(conn)
        conn.execute("UPDATE concerts SET code = 'ecou-demo', uploads_open = true, data_label = 'real' WHERE id = %s", (cid,))
        tour = conn.execute("SELECT tour_id FROM concerts WHERE id = %s", (cid,)).fetchone()[0]
        closed = make_concert(conn)
        conn.execute("UPDATE concerts SET uploads_open = false WHERE id = %s", (closed,))
        other = make_concert(conn)  # another tour altogether
    client = storage.internal_client(Settings())
    for bucket in ("raw",):
        if not client.bucket_exists(bucket):
            client.make_bucket(bucket)
    return {"concert": cid, "tour": tour, "closed": closed, "other": other}


def new_fan(db_url, concert, *, promo=True) -> dict:
    token = uuid.uuid4().hex + uuid.uuid4().hex
    with psycopg.connect(db_url, autocommit=True) as conn:
        fan = conn.execute(
            "INSERT INTO fans (concert_id, token_hash, consent_processing_at, consent_promo, consent_version)"
            " VALUES (%s, %s, now(), %s, 'v1') RETURNING id", (concert, hashlib.sha256(token.encode()).hexdigest(), promo)
        ).fetchone()[0]
    return {"id": fan, "token": token, "headers": {"X-Fan-Token": token}}


def add_media(db_url, concert, *, fan=None, user=None, size=1, pending=False, age_min=0) -> None:
    meta = '{"upload_pending": true}' if pending else "{}"
    with psycopg.connect(db_url, autocommit=True) as conn:
        conn.execute(
            "INSERT INTO media (concert_id, fan_id, user_id, source, type, storage_key, sha256, mime, size_bytes, status,"
            " consent_promo, meta, created_at) VALUES (%s, %s, %s, %s, 'video', 'k', 'h', 'video/mp4', %s, 'uploaded',"
            " true, %s::jsonb, now() - make_interval(mins => %s))",
            (concert, fan, user, "fan" if fan else "pro", size, meta, age_min))


def body(concert, name="clip.mov", size=10 * MB, mime="video/quicktime"):
    return {"concert_id": str(concert), "filename": name, "mime": mime, "size": size}


def presign(api_url, concert, headers=None, **kw):
    return httpx.post(f"{api_url}/api/uploads/presign", json=body(concert, **kw), headers=headers or {})


def test_tc_rol_08_presign_without_a_valid_session_is_403(api_url, world):
    assert presign(api_url, world["concert"]).status_code == 403
    assert presign(api_url, world["concert"], {"X-Fan-Token": "inventat"}).status_code == 403
    assert presign(api_url, world["concert"], {"Cookie": "tm_session=gunoi"}).status_code == 403


def test_tc_tmi_04_fan_limits_and_closed_uploads(db_url, api_url, world):
    c = world["concert"]
    full = new_fan(db_url, c)
    for _ in range(10):
        add_media(db_url, c, fan=full["id"])
    refused = presign(api_url, c, full["headers"])
    assert refused.status_code == 409 and "10 fișiere" in refused.json()["detail"]  # the 11th file

    fan = new_fan(db_url, c)
    big = presign(api_url, c, fan["headers"], size=600 * MB)
    assert big.status_code == 413 and "500 MB" in big.json()["detail"]

    heavy = new_fan(db_url, c)
    for _ in range(4):
        add_media(db_url, c, fan=heavy["id"], size=480 * MB)  # 1.9 GB already used
    over = presign(api_url, c, heavy["headers"], size=200 * MB)
    assert over.status_code == 413 and "2 GB" in over.json()["detail"]
    assert presign(api_url, c, heavy["headers"], size=50 * MB).status_code == 200  # still fits

    closed_fan = new_fan(db_url, world["closed"])
    closed = presign(api_url, world["closed"], closed_fan["headers"])
    assert closed.status_code == 403 and "închisă" in closed.json()["detail"]
    assert presign(api_url, c, closed_fan["headers"]).status_code == 403  # a session for another concert

    ok = presign(api_url, c, fan["headers"], name="Ecou.MOV")
    assert ok.status_code == 200, ok.text
    data = ok.json()
    assert set(data) == {"media_id", "put_url", "expires_at"}
    expires = datetime.fromisoformat(data["expires_at"])
    assert 14 * 60 <= (expires - datetime.now(timezone.utc)).total_seconds() <= 15 * 60 + 5  # 15 minutes
    assert f"/raw/concerts/{c}/media/{data['media_id']}.mov" in data["put_url"]
    assert presign(api_url, c, fan["headers"], name="document.pdf", mime="application/pdf").status_code == 415


def test_confirmed_media_without_meta_still_counts_toward_the_limit(db_url, api_url, world):
    """`media.meta` is nullable: a row without it (older ingest, seed) is a normal file, not a pending URL."""
    c = world["concert"]
    fan = new_fan(db_url, c)
    for _ in range(10):
        add_media(db_url, c, fan=fan["id"], age_min=60)
    with psycopg.connect(db_url, autocommit=True) as conn:
        conn.execute("UPDATE media SET meta = NULL WHERE fan_id = %s", (fan["id"],))
    assert presign(api_url, c, fan["headers"]).status_code == 409
    assert len(httpx.get(f"{api_url}/api/fan/{fan['token']}").json()["media"]) == 10


def test_expired_reservations_and_pending_rows_do_not_block_or_show(db_url, api_url, world):
    c = world["concert"]
    fan = new_fan(db_url, c)
    for _ in range(10):
        add_media(db_url, c, fan=fan["id"], pending=True, age_min=30)  # URLs issued 30 minutes ago, never used
    assert presign(api_url, c, fan["headers"]).status_code == 200  # expired reservations are free again
    page = httpx.get(f"{api_url}/api/fan/{fan['token']}")
    assert page.status_code == 200 and page.json()["media"] == []  # unconfirmed uploads are not "files"


def test_tc_tmi_05_upload_goes_straight_to_minio_and_complete_queues_ingest_once(db_url, api_url, world):
    c = world["concert"]
    fan = new_fan(db_url, c, promo=False)
    data = presign(api_url, c, fan["headers"]).json()
    mid = data["media_id"]

    early = httpx.post(f"{api_url}/api/media/{mid}/complete", headers=fan["headers"])
    assert early.status_code == 409  # nothing in MinIO yet: no job
    payload = b"\x00\x00\x00\x18ftypqt  " + b"x" * 4096
    put = httpx.put(data["put_url"], content=payload)
    assert put.status_code == 200, put.text  # the phone talks to MinIO, not to the API

    first = httpx.post(f"{api_url}/api/media/{mid}/complete", headers=fan["headers"])
    again = httpx.post(f"{api_url}/api/media/{mid}/complete", headers=fan["headers"])
    assert first.status_code == 202 and first.json()["already_completed"] is False
    assert again.status_code == 202 and again.json() == {"job_id": first.json()["job_id"], "already_completed": True}

    with psycopg.connect(db_url) as conn:
        jobs = conn.execute("SELECT status FROM jobs WHERE kind = 'ingest_media' AND payload ->> 'media_id' = %s", (mid,)).fetchall()
        row = conn.execute("SELECT source, status, consent_promo, size_bytes, storage_key, meta ? 'upload_pending', fan_id"
                           " FROM media WHERE id = %s", (mid,)).fetchone()
    assert jobs == [("queued",)]  # exactly one job
    assert row[:4] == ("fan", "uploaded", False, len(payload))  # consent copied from the fan, real size from MinIO
    assert row[4] == f"concerts/{c}/media/{mid}.mov" and row[5] is False and row[6] == fan["id"]
    client: Minio = storage.internal_client(Settings())
    assert client.stat_object("raw", row[4]).size == len(payload)

    stranger = new_fan(db_url, c)  # someone else's media is never confirmed to exist
    assert httpx.post(f"{api_url}/api/media/{mid}/complete", headers=stranger["headers"]).status_code == 404
    page = httpx.get(f"{api_url}/api/fan/{fan['token']}").json()
    assert [m["id"] for m in page["media"]] == [mid]  # now it is a file of the fan


def test_tc_tmi_07_photographer_and_team_uploads(db_url, api_url, world):
    c = world["concert"]
    with psycopg.connect(db_url, autocommit=True) as conn:
        other_tour = conn.execute("SELECT tour_id FROM concerts WHERE id = %s", (world["other"],)).fetchone()[0]
        foto = member_headers(conn, world["tour"], "photographer")
        tm = member_headers(conn, world["tour"], "tour_manager")
        crew = member_headers(conn, world["tour"], "crew")
        outsider = member_headers(conn, other_tour, "photographer")  # a photographer of another tour

    huge = presign(api_url, c, foto, name="regie.mov", size=3 * GB)  # far over a fan's 500 MB, within 4 GB
    assert huge.status_code == 200, huge.text
    assert presign(api_url, c, foto, size=5 * GB).status_code == 413
    with psycopg.connect(db_url) as conn:
        source, promo = conn.execute("SELECT source, consent_promo FROM media WHERE id = %s",
                                     (huge.json()["media_id"],)).fetchone()
    assert (source, promo) == ("pro", True)

    team = presign(api_url, c, tm, name="backstage.jpg", mime="image/jpeg")
    assert team.status_code == 200
    with psycopg.connect(db_url) as conn:
        assert conn.execute("SELECT source, type FROM media WHERE id = %s", (team.json()["media_id"],)).fetchone() == ("team", "photo")

    assert presign(api_url, c, crew).status_code == 403  # crew does not upload
    assert presign(api_url, c, outsider).status_code in (403, 404)


def test_tc_tmi_07_photographer_is_capped_at_200_files(db_url, api_url, world):
    c = world["concert"]
    with psycopg.connect(db_url, autocommit=True) as conn:
        foto = member_headers(conn, world["tour"], "photographer")
        user = conn.execute("SELECT id FROM users ORDER BY created_at DESC LIMIT 1").fetchone()[0]
    for _ in range(200):
        add_media(db_url, c, user=user)
    full = presign(api_url, c, foto)
    assert full.status_code == 409 and "200 fișiere" in full.json()["detail"]


def test_tc_tmi_26_tour_manager_closes_uploads_and_ends_the_concert(db_url, api_url, world):
    with psycopg.connect(db_url, autocommit=True) as conn:
        cid = make_concert(conn)
        conn.execute("UPDATE concerts SET uploads_open = true, status = 'today' WHERE id = %s", (cid,))
        tour = conn.execute("SELECT tour_id FROM concerts WHERE id = %s", (cid,)).fetchone()[0]
        tm = member_headers(conn, tour, "tour_manager")
        crew = member_headers(conn, tour, "crew")
    fan = new_fan(db_url, cid)
    assert presign(api_url, cid, fan["headers"]).status_code == 200

    closed = httpx.patch(f"{api_url}/api/concerts/{cid}", json={"uploads_open": False}, headers=tm)
    assert closed.status_code == 200 and closed.json()["uploads_open"] is False
    assert presign(api_url, cid, fan["headers"]).status_code == 403  # presign is refused after closing

    done = httpx.patch(f"{api_url}/api/concerts/{cid}", json={"status": "done"}, headers=tm)
    assert done.status_code == 200 and done.json() == {"concert_id": str(cid), "uploads_open": False, "status": "done"}
    assert httpx.patch(f"{api_url}/api/concerts/{cid}", json={}, headers=tm).status_code == 422
    assert httpx.patch(f"{api_url}/api/concerts/{cid}", json={"status": "finished"}, headers=tm).status_code == 422
    assert httpx.patch(f"{api_url}/api/concerts/{cid}", json={"uploads_open": True}, headers=crew).status_code == 403
    assert httpx.patch(f"{api_url}/api/concerts/{cid}", json={"uploads_open": True}).status_code == 401

"""#16: fan session from the QR, consent, personal link and deletion (T01 §2).

Covers TC-ROL-08 (session part; the presign part belongs to #19), TC-ROL-12, TC-ROL-13, TC-ROL-22 (needs_rerender)
and the fan_token filter of GET /api/events. TC-ROL-09 and TC-ROL-11 are browser tests (#17, #24).
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import time
import uuid

import httpx
import psycopg
import pytest
from tourmind_common import events

from app import storage
from app.config import Settings
from app.main import create_app
from tests.support.api import api_url  # noqa: F401  (fixture)
from tests.support.db import db_url, make_concert  # noqa: F401  (fixture)

pytestmark = pytest.mark.integration

CONSENT = {"consent_processing": True, "consent_promo": False, "consent_version": "2026-12-draft"}
NOT_FOUND = {"detail": "nu există"}


def _run(coro):
    loop = asyncio.SelectorEventLoop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


def _call(settings, fn):
    async def go():
        app = create_app(settings)
        async with app.router.lifespan_context(app):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="https://tourmind.demo") as client:
                return await fn(client)
    return _run(go())


@pytest.fixture(scope="module")
def concert(db_url):
    with psycopg.connect(db_url, autocommit=True) as conn:
        cid = make_concert(conn)
        conn.execute("UPDATE concerts SET code = 'ecou-demo', uploads_open = true WHERE id = %s", (cid,))
    return cid


@pytest.fixture
def settings(db_url):
    return Settings(database_url=db_url)


def _session(client, **overrides):
    return client.post("/api/fan/sessions", json={"concert_code": "ecou-demo", **CONSENT, **overrides})


def test_tc_rol_08_without_mandatory_consent_no_session_is_created(db_url, concert, settings):
    async def go(client):
        missing = await client.post("/api/fan/sessions", json={"concert_code": "ecou-demo", "consent_version": "v1"})
        refused = await _session(client, consent_processing=False)
        return missing.status_code, refused.status_code, refused.headers.get("set-cookie")

    missing, refused, cookie = _call(settings, go)
    assert (missing, refused, cookie) == (422, 422, None)
    with psycopg.connect(db_url) as conn:
        assert conn.execute("SELECT count(*) FROM fans WHERE concert_id = %s", (concert,)).fetchone()[0] == 0


def test_session_stores_only_the_token_hash_and_the_consents(db_url, concert, settings):
    async def go(client):
        plain = await _session(client)
        promo = await _session(client, consent_promo=True, email="Ana@Exemplu.ro ")
        unknown = await _session(client)  # same concert
        other = await client.post("/api/fan/sessions", json={"concert_code": "nu-exista", **CONSENT})
        return plain, promo, unknown, other

    plain, promo, _, other = _call(settings, go)
    assert plain.status_code == 201 and other.status_code == 404
    body = plain.json()
    token = body["fan_token"]
    assert len(token) >= 43 and body["fan_url"].endswith(f"/f/{token}")  # 32 random bytes, urlsafe
    cookie = plain.headers["set-cookie"].lower()
    assert "tm_fan=" in cookie and "httponly" in cookie and "secure" in cookie and "samesite=lax" in cookie

    with psycopg.connect(db_url) as conn:
        row = conn.execute("SELECT token_hash, consent_promo, consent_promo_at, consent_processing_at, consent_version,"
                           " email FROM fans WHERE token_hash = %s", (hashlib.sha256(token.encode()).hexdigest(),)).fetchone()
        assert row is not None and token not in row[0]  # only the hash is stored, never the token itself
        assert row[1] is False and row[2] is None and row[3] is not None and row[4] == "2026-12-draft"
        promo_row = conn.execute("SELECT consent_promo, consent_promo_at, email FROM fans WHERE token_hash = %s",
                                 (hashlib.sha256(promo.json()["fan_token"].encode()).hexdigest(),)).fetchone()
    assert promo_row[0] is True and promo_row[1] is not None and promo_row[2] == "ana@exemplu.ro"
    assert plain.json()["fan_token"] != promo.json()["fan_token"]


def _fan_with_media(db_url, concert, name, *, objects=True):
    """A fan created through the API-compatible schema, with one placed clip, one window and one personal render."""
    token = uuid.uuid4().hex + uuid.uuid4().hex
    mc = storage.internal_client(Settings())
    with psycopg.connect(db_url, autocommit=True) as conn:
        fan = conn.execute(
            "INSERT INTO fans (concert_id, token_hash, consent_processing_at, consent_promo, consent_version)"
            " VALUES (%s, %s, now(), true, 'v1') RETURNING id", (concert, hashlib.sha256(token.encode()).hexdigest())
        ).fetchone()[0]
        media = conn.execute(
            "INSERT INTO media (concert_id, fan_id, source, type, storage_key, sha256, mime, size_bytes, status,"
            " consent_promo, original_filename) VALUES (%s, %s, 'fan', 'video', 'k', %s, 'video/mp4', 1, 'placed', true, %s)"
            " RETURNING id", (concert, fan, name, f"{name}.mov")).fetchone()[0]
        raw_key = storage.media_raw_key(concert, media, ".mov")
        derived = [storage.media_derived_key(concert, media, "proxy.mp4"), storage.media_thumb_key(concert, media, 0)]
        conn.execute("UPDATE media SET storage_key = %s, proxy_key = %s, thumbs_prefix = %s WHERE id = %s",
                     (raw_key, derived[0], f"concerts/{concert}/media/{media}/thumbs/", media))
        conn.execute("INSERT INTO media_windows (media_id, concert_id, t0, t1, concert_t0) VALUES (%s, %s, 0, 2, 5)",
                     (media, concert))
        render = conn.execute(
            "INSERT INTO renders (concert_id, fan_id, kind, status, storage_key) VALUES (%s, %s, 'personal_clip',"
            " 'ready', %s) RETURNING id", (concert, fan, storage.render_key(concert, uuid.uuid4(), ".mp4"))).fetchone()[0]
        render_key = conn.execute("SELECT storage_key FROM renders WHERE id = %s", (render,)).fetchone()[0]
    if objects:
        for bucket in ("raw", "derived", "renders"):
            if not mc.bucket_exists(bucket):
                mc.make_bucket(bucket)
        import io
        for bucket, key in (("raw", raw_key), ("derived", derived[0]), ("derived", derived[1]), ("renders", render_key)):
            mc.put_object(bucket, key, io.BytesIO(b"x"), length=1)
    return {"token": token, "fan": str(fan), "media": str(media), "render": str(render),
            "keys": {"raw": [raw_key], "derived": derived, "renders": [render_key]}}


def test_personal_link_shows_only_the_fans_own_files_even_from_a_fresh_browser(db_url, concert, settings):
    ana = _fan_with_media(db_url, concert, "ana", objects=False)
    mihai = _fan_with_media(db_url, concert, "mihai", objects=False)

    async def go(client):
        return await client.get(f"/api/fan/{ana['token']}")  # no cookie: a new browser opens the saved link

    resp = _call(settings, go)
    assert resp.status_code == 200
    data = resp.json()
    assert [m["id"] for m in data["media"]] == [ana["media"]]
    assert mihai["media"] not in resp.text and data["concert"]["code"] == "ecou-demo"
    assert [r["id"] for r in data["renders"]] == [ana["render"]]


def test_tc_rol_12_another_fans_token_and_invented_tokens_all_get_the_same_404(db_url, concert, settings):
    ana = _fan_with_media(db_url, concert, "ana2", objects=False)
    mihai = _fan_with_media(db_url, concert, "mihai2", objects=False)

    async def go(client):
        client.cookies.set("tm_fan", ana["token"], domain="tourmind.demo")
        return (await client.get(f"/api/fan/{mihai['token']}"),
                await client.get(f"/api/fan/{uuid.uuid4().hex}"),
                await client.get(f"/api/fan/{ana['token']}"),
                await client.delete(f"/api/fan/{mihai['token']}"))

    other, invented, own, delete_other = _call(settings, go)
    assert (other.status_code, invented.status_code, delete_other.status_code) == (404, 404, 404)
    assert other.json() == invented.json() == delete_other.json() == NOT_FOUND  # same body: no token is confirmed
    assert own.status_code == 200
    with psycopg.connect(db_url) as conn:  # the refused DELETE touched nothing
        assert conn.execute("SELECT count(*) FROM media WHERE fan_id = %s", (mihai["fan"],)).fetchone()[0] == 1


def test_tc_rol_13_delete_removes_rows_objects_and_personal_renders(db_url, concert, settings):
    ioana = _fan_with_media(db_url, concert, "ioana")
    radu = _fan_with_media(db_url, concert, "radu")
    mc = storage.internal_client(Settings())

    async def go(client):
        client.cookies.set("tm_fan", ioana["token"], domain="tourmind.demo")
        deleted = await client.delete(f"/api/fan/{ioana['token']}")
        after = await client.get(f"/api/fan/{ioana['token']}")
        return deleted, after

    deleted, after = _call(settings, go)
    assert deleted.status_code == 204
    assert 'tm_fan=""' in deleted.headers.get("set-cookie", "") or "max-age=0" in deleted.headers.get("set-cookie", "").lower()
    assert after.status_code == 404
    with psycopg.connect(db_url) as conn:
        for table, col, val in (("media", "fan_id", ioana["fan"]), ("renders", "fan_id", ioana["fan"]),
                                ("media_windows", "media_id", ioana["media"]), ("fans", "id", ioana["fan"])):
            assert conn.execute(f"SELECT count(*) FROM {table} WHERE {col} = %s", (val,)).fetchone()[0] == 0, table
        assert conn.execute("SELECT count(*) FROM media WHERE fan_id = %s", (radu["fan"],)).fetchone()[0] == 1

    for bucket in ("raw", "derived", "renders"):  # listed by the fan's own ids: nothing is left (T01 TC-ROL-13)
        left = [o.object_name for o in mc.list_objects(bucket, prefix=f"concerts/{concert}/", recursive=True)
                if ioana["media"] in o.object_name or ioana["render"] in o.object_name]
        assert left == [], (bucket, left)
        kept = [o.object_name for o in mc.list_objects(bucket, prefix=f"concerts/{concert}/", recursive=True)
                if radu["media"] in o.object_name]
        assert bucket == "renders" or kept, f"the other fan's objects in {bucket} must stay"


def test_tc_rol_22_official_render_that_used_the_deleted_media_needs_rerender(db_url, concert, settings):
    fan = _fan_with_media(db_url, concert, "needs", objects=False)
    with psycopg.connect(db_url, autocommit=True) as conn:
        edl = conn.execute("INSERT INTO edl (concert_id, mode, kind, json, fallback_used) VALUES (%s, 'tour',"
                           " 'aftermovie', %s::jsonb, false) RETURNING id",
                           (concert, json.dumps({"shots": [{"media": fan["media"]}]}))).fetchone()[0]
        approved = conn.execute("INSERT INTO renders (concert_id, edl_id, kind, status) VALUES (%s, %s, 'aftermovie',"
                                " 'approved') RETURNING id", (concert, edl)).fetchone()[0]

    async def go(client):
        return await client.delete(f"/api/fan/{fan['token']}")

    assert _call(settings, go).status_code == 204
    with psycopg.connect(db_url) as conn:
        assert conn.execute("SELECT status FROM renders WHERE id = %s", (approved,)).fetchone()[0] == "needs_rerender"


def test_events_with_fan_token_only_stream_that_fans_media(db_url, api_url, concert):
    ana = _fan_with_media(db_url, concert, "sse-ana", objects=False)
    mihai = _fan_with_media(db_url, concert, "sse-mihai", objects=False)
    assert httpx.get(f"{api_url}/api/events", params={"fan_token": "inventat"}).status_code == 404

    with httpx.Client(timeout=5) as client, \
            client.stream("GET", f"{api_url}/api/events", params={"fan_token": ana["token"]}) as resp:
        assert resp.status_code == 200
        lines = resp.iter_lines()
        assert next(lines) == ": connected"
        with psycopg.connect(db_url, autocommit=True) as conn:
            events.publish(conn, "media", id=mihai["media"], concert_id=concert, fan_id=mihai["fan"], status="placed")
            events.publish(conn, "job", id=str(uuid.uuid4()), concert_id=concert, status="running")  # no fan_id
            started = time.monotonic()
            events.publish(conn, "media", id=ana["media"], concert_id=concert, fan_id=ana["fan"], status="placed")
        first = next(line for line in lines if line.startswith("data:"))
        assert time.monotonic() - started < 2
        got = json.loads(first[len("data:"):])
        assert got["id"] == ana["media"] and got["fan_id"] == ana["fan"]  # Mihai's and the job's events were skipped

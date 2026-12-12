"""#15: member login, per-tour roles, permissions matrix, cost stripping and demo role switch (T01 §1, §3).

Covers TC-ROL-01, TC-ROL-02, TC-ROL-03, TC-ROL-04 (matrix runner), TC-ROL-05, TC-ROL-06, TC-ROL-15.
"""
from __future__ import annotations

import asyncio
from datetime import date
from typing import Any

import httpx
import psycopg
import pytest

from app.config import Settings
from app.deps.permissions import COST_KEYS, hash_password
from app.main import create_app
from tests.permissions_matrix import MEMBER_ROLES, active_matrix
from tests.support.db import db_url  # noqa: F401  (fixture)
from tests.support.radar_data import seed_radar

pytestmark = pytest.mark.integration

DEMO_PASSWORD = "demo-password-2026"
ROLE_TO_EMAIL = {
    "tour_manager": "tm@tourmind.demo",
    "artist": "artist@tourmind.demo",
    "crew": "crew@tourmind.demo",
    "label": "label@tourmind.demo",
    "photographer": "foto@tourmind.demo",
}


def _run(coro):
    loop = asyncio.SelectorEventLoop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


@pytest.fixture(scope="module")
def world(db_url):
    """Seeds the Ecou tour + venues + concerts and the 5 demo accounts on @tourmind.demo with Argon2 hashes."""
    pw_hash = hash_password(DEMO_PASSWORD)
    with psycopg.connect(db_url, autocommit=True) as conn:
        data = seed_radar(conn)
        role_users: dict[str, Any] = {}
        for short, role in (
            ("tm", "tour_manager"),
            ("artist", "artist"),
            ("crew", "crew"),
            ("label", "label"),
            ("foto", "photographer"),
        ):
            uid = data["users"][short]
            email = ROLE_TO_EMAIL[role]
            conn.execute(
                "UPDATE users SET email = %s, name = %s, password_hash = %s WHERE id = %s",
                (email, short.upper(), pw_hash, uid),
            )
            role_users[role] = uid
        # Also create a media row so any media moderation endpoint added later has a valid UUID.
        media_id = conn.execute(
            "INSERT INTO media (concert_id, source, type, storage_key, sha256, mime, size_bytes, status, consent_promo)"
            " VALUES (%s, 'pro', 'video', 'raw/test.mp4', 'deadbeef', 'video/mp4', 1024, 'uploaded', true) RETURNING id",
            (data["concerts"]["ecou-cluj"],),
        ).fetchone()[0]
        # A rider (21 §7, #35), so the rider endpoints have a valid id.
        document = conn.execute(
            "INSERT INTO documents (tour_id, kind, title, storage_key, mime, visibility) VALUES"
            " (%s, 'rider', 'rider.pdf', 'tours/x/docs/x.pdf', 'application/pdf', 'team') RETURNING id",
            (data["tour"],)).fetchone()[0]
        data["rider_id"] = conn.execute(
            "INSERT INTO riders (tour_id, document_id, version) VALUES (%s, %s, 1) RETURNING id",
            (data["tour"], document)).fetchone()[0]
        data["audit_id"] = conn.execute(
            "INSERT INTO rider_audits (rider_id, concert_id, venue_id, status, counts, stage_plot)"
            " SELECT %s, id, venue_id, 'done', '{}', '{\"stage\": {\"width_m\": 12, \"depth_m\": 7}, \"elements\": []}'"
            " FROM concerts WHERE id = %s RETURNING id",
            (data["rider_id"], data["concerts"]["ecou-cluj"])).fetchone()[0]
        data["email_id"] = conn.execute(
            "INSERT INTO rider_emails (audit_id, to_email, subject, body) VALUES (%s, NULL, 'subiect', 'text')"
            " RETURNING id", (data["audit_id"],)).fetchone()[0]
        data["role_users"] = role_users
        data["media_id"] = media_id
        return data


async def _with_app(settings: Settings, fn):
    app = create_app(settings)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="https://tourmind.demo") as client:
            return await fn(app, client)


def _all_keys(value: Any):
    if isinstance(value, dict):
        for k, v in value.items():
            yield k
            yield from _all_keys(v)
    elif isinstance(value, list):
        for item in value:
            yield from _all_keys(item)


def test_tc_rol_01_login_cookie_me_and_logout(db_url, world):
    settings = Settings(database_url=db_url, demo_password=DEMO_PASSWORD, demo_mode=False)

    async def scenario(_app, client: httpx.AsyncClient):
        r_login = await client.post("/api/auth/login", json={"email": "tm@tourmind.demo", "password": DEMO_PASSWORD})
        assert r_login.status_code == 200, r_login.text
        set_cookie = r_login.headers.get("set-cookie", "")
        lowered = set_cookie.lower()
        assert "tm_session=" in set_cookie
        assert "httponly" in lowered
        assert "secure" in lowered
        assert "samesite=lax" in lowered

        r_me = await client.get("/api/me")
        assert r_me.status_code == 200, r_me.text
        me = r_me.json()
        assert me["email"] == "tm@tourmind.demo"
        ecou = next(t for t in me["tours"] if t["tour_id"] == str(world["tour"]))
        assert ecou["name"] == "Ecou"
        assert ecou["role"] == "tour_manager"

        r_logout = await client.post("/api/auth/logout")
        assert r_logout.status_code == 200

        r_after = await client.get("/api/me")
        assert r_after.status_code == 401

    _run(_with_app(settings, scenario))


def test_tc_rol_02_password_hashes_and_uniform_401(db_url, world):
    with psycopg.connect(db_url) as conn:
        rows = conn.execute(
            "SELECT email, password_hash FROM users WHERE email LIKE '%@tourmind.demo'"
        ).fetchall()
    assert len(rows) == 5
    for _email, pw_hash in rows:
        assert pw_hash.startswith(("$2b$", "$argon2"))
        assert DEMO_PASSWORD not in pw_hash

    settings = Settings(database_url=db_url, demo_password=DEMO_PASSWORD, demo_mode=False)

    async def scenario(_app, client: httpx.AsyncClient):
        wrong_pw = await client.post("/api/auth/login", json={"email": "tm@tourmind.demo", "password": "gresit"})
        unknown = await client.post("/api/auth/login", json={"email": "inexistent@tourmind.demo", "password": "gresit"})
        assert wrong_pw.status_code == 401
        assert unknown.status_code == 401
        assert wrong_pw.json() == unknown.json()

    _run(_with_app(settings, scenario))


def test_tc_rol_03_role_is_per_tour(db_url, world):
    with psycopg.connect(db_url, autocommit=True) as conn:
        other_tour = conn.execute(
            "INSERT INTO tours (name, artist_name) VALUES ('Turneu Secundar', 'Artist Y') RETURNING id"
        ).fetchone()[0]
        conn.execute(
            "INSERT INTO tour_members (tour_id, user_id, role) VALUES (%s, %s, 'tour_manager')",
            (other_tour, world["role_users"]["crew"]),
        )

    settings = Settings(database_url=db_url, demo_password=DEMO_PASSWORD, demo_mode=False)

    async def scenario(_app, client: httpx.AsyncClient):
        login = await client.post("/api/auth/login", json={"email": "crew@tourmind.demo", "password": DEMO_PASSWORD})
        assert login.status_code == 200

        # On other_tour, crew@ is tour_manager -> 201
        ok_resp = await client.post(
            f"/api/tours/{other_tour}/members",
            json={"email": "coleg-nou@tourmind.demo", "role": "crew"},
        )
        assert ok_resp.status_code == 201, ok_resp.text

        # On Ecou, crew@ is crew -> 403 on the exact same tour_manager action
        forbidden = await client.post(
            f"/api/tours/{world['tour']}/members",
            json={"email": "coleg-nou@tourmind.demo", "role": "crew"},
        )
        assert forbidden.status_code == 403

    _run(_with_app(settings, scenario))


def test_tc_rol_04_permissions_matrix(db_url, world):
    settings = Settings(
        database_url=db_url,
        demo_password=DEMO_PASSWORD,
        demo_mode=False,
        today_override=date(2027, 2, 28),
    )

    async def scenario(app, _anon_client: httpx.AsyncClient):
        rows = active_matrix(app)
        assert len(rows) >= 6

        transport = httpx.ASGITransport(app=app)
        # Unauthenticated requests to every matrix endpoint must get 401
        async with httpx.AsyncClient(transport=transport, base_url="https://tourmind.demo") as anon:
            for row in rows:
                path = row.build_path(world)
                kwargs = {"headers": row.headers} if row.headers else {}
                if isinstance(row.body, dict):
                    kwargs["json"] = row.body
                elif isinstance(row.body, str):
                    kwargs["content"] = row.body
                resp = await anon.request(row.method, path, **kwargs)
                assert resp.status_code == 401, f"anon {row.action} got {resp.status_code}: {resp.text}"

        # Every (matrix row × member role) pair must match 01 §4
        for role in MEMBER_ROLES:
            async with httpx.AsyncClient(transport=transport, base_url="https://tourmind.demo") as c:
                r = await c.post("/api/auth/login", json={"email": ROLE_TO_EMAIL[role], "password": DEMO_PASSWORD})
                assert r.status_code == 200
                for row in rows:
                    path = row.build_path(world)
                    kwargs = {"headers": row.headers} if row.headers else {}
                    if isinstance(row.body, dict):
                        kwargs["json"] = row.body
                    elif isinstance(row.body, str):
                        kwargs["content"] = row.body
                    resp = await c.request(row.method, path, **kwargs)
                    if role in row.allowed_roles:
                        assert resp.status_code in row.ok_statuses, (
                            f"{role} allowed on {row.action}, got {resp.status_code}: {resp.text}"
                        )
                    else:
                        assert resp.status_code == 403, (
                            f"{role} forbidden on {row.action}, got {resp.status_code}: {resp.text}"
                        )

    _run(_with_app(settings, scenario))


def test_tc_rol_05_crew_forbidden_on_admin_and_cost_endpoints(db_url, world):
    settings = Settings(
        database_url=db_url,
        demo_password=DEMO_PASSWORD,
        demo_mode=False,
        today_override=date(2027, 2, 28),
    )

    async def scenario(_app, client: httpx.AsyncClient):
        r = await client.post("/api/auth/login", json={"email": "crew@tourmind.demo", "password": DEMO_PASSWORD})
        assert r.status_code == 200

        brasov = world["concerts"]["ecou-brasov"]
        checks = [
            ("PATCH", f"/api/concerts/{brasov}/costs", {"json": {"cost_total_ron": "75000.00"}}),
            ("POST", f"/api/tours/{world['tour']}/members", {"json": {"email": "x@tourmind.demo", "role": "crew"}}),
            ("POST", f"/api/concerts/{brasov}/proposals", {}),
            (
                "POST",
                f"/api/tours/{world['tour']}/ticket-sales",
                {"content": "concert_code,date,zone_code,sold\n", "headers": {"content-type": "text/csv"}},
            ),
            ("GET", f"/api/tours/{world['tour']}/radar", {}),
            ("GET", f"/api/concerts/{brasov}/radar", {}),
        ]
        for method, path, kwargs in checks:
            resp = await client.request(method, path, **kwargs)
            assert resp.status_code == 403, f"{method} {path} returned {resp.status_code}"

    _run(_with_app(settings, scenario))


def test_tc_rol_06_artist_and_label_never_receive_cost_fields_over_real_session(db_url, world):
    settings = Settings(
        database_url=db_url,
        demo_password=DEMO_PASSWORD,
        demo_mode=False,
        today_override=date(2027, 2, 28),
    )

    async def scenario(app, _client: httpx.AsyncClient):
        transport = httpx.ASGITransport(app=app)
        brasov = world["concerts"]["ecou-brasov"]
        for role in ("artist", "label"):
            async with httpx.AsyncClient(transport=transport, base_url="https://tourmind.demo") as c:
                assert (await c.post(
                    "/api/auth/login",
                    json={"email": ROLE_TO_EMAIL[role], "password": DEMO_PASSWORD},
                )).status_code == 200
                r_tour = await c.get(f"/api/tours/{world['tour']}/radar")
                r_concert = await c.get(f"/api/concerts/{brasov}/radar")
                assert r_tour.status_code == 200 and r_concert.status_code == 200
                assert not (set(_all_keys(r_tour.json())) & COST_KEYS)
                assert not (set(_all_keys(r_concert.json())) & COST_KEYS)

    _run(_with_app(settings, scenario))


def test_tc_rol_15_demo_switch_role_404_when_demo_mode_off_and_works_when_on(db_url, world):
    # 1. Without DEMO_MODE -> 404 (both anonymous and logged-in)
    off_settings = Settings(database_url=db_url, demo_password=DEMO_PASSWORD, demo_mode=False)

    async def off_scenario(_app, client: httpx.AsyncClient):
        assert (await client.post("/api/demo/switch-role", json={"role": "artist"})).status_code == 404
        assert (await client.post("/api/auth/login",
                                  json={"email": "tm@tourmind.demo", "password": DEMO_PASSWORD})).status_code == 200
        assert (await client.post("/api/demo/switch-role", json={"role": "artist"})).status_code == 404

    _run(_with_app(off_settings, off_scenario))

    # 2. With DEMO_MODE=1 -> switches session role and enforces the chosen role on the server
    on_settings = Settings(
        database_url=db_url,
        demo_password=DEMO_PASSWORD,
        demo_mode=True,
        today_override=date(2027, 2, 28),
    )

    async def on_scenario(_app, client: httpx.AsyncClient):
        assert (await client.post("/api/demo/switch-role", json={"role": "artist"})).status_code == 401
        assert (await client.post("/api/auth/login",
                                  json={"email": "tm@tourmind.demo", "password": DEMO_PASSWORD})).status_code == 200

        brasov = world["concerts"]["ecou-brasov"]
        # Switch to artist -> costs stripped on radar, 403 on PATCH costs
        r_sw = await client.post("/api/demo/switch-role", json={"role": "artist"})
        assert r_sw.status_code == 200
        assert r_sw.json()["demo_role"] == "artist"
        ecou = next(t for t in r_sw.json()["tours"] if t["tour_id"] == str(world["tour"]))
        assert ecou["role"] == "artist" and ecou["member_role"] == "tour_manager"

        r_radar = await client.get(f"/api/concerts/{brasov}/radar")
        assert r_radar.status_code == 200
        assert not (set(_all_keys(r_radar.json())) & COST_KEYS)
        assert (await client.patch(f"/api/concerts/{brasov}/costs",
                                   json={"cost_total_ron": "75000.00"})).status_code == 403

        # Switch to crew -> 403 even on reading radar
        assert (await client.post("/api/demo/switch-role", json={"role": "crew"})).status_code == 200
        assert (await client.get(f"/api/concerts/{brasov}/radar")).status_code == 403

    _run(_with_app(on_settings, on_scenario))

"""TC-TMI-23 · TMI-11: recompute-reactions answers 409 on a demonstrative concert and leaves its curve untouched;
GET /reactions follows the report permissions (01 §4)."""
import httpx
import psycopg
import pytest

from app.config import Settings
from tests.api.test_auth_members import DEMO_PASSWORD, ROLE_TO_EMAIL, _run, _with_app, world  # noqa: F401  (fixtures)
from tests.support.db import db_url  # noqa: F401  (fixture)

pytestmark = pytest.mark.integration

CHECKSUM = """
SELECT md5(coalesce((SELECT string_agg(concat_ws('|', t, reaction, n_sources, confidence), ',' ORDER BY t)
                     FROM reaction_timeline WHERE concert_id = %(c)s), '')
        || coalesce((SELECT string_agg(concat_ws('|', song_id, mean, peak, n_users), ',' ORDER BY song_id)
                     FROM reactions WHERE concert_id = %(c)s), ''))
"""


@pytest.fixture(scope="module")
def cluj(db_url, world):
    """Cluj (demonstrative) with a seeded curve and one song reaction, as the seed script will leave it."""
    cid = world["concerts"]["ecou-cluj"]
    with psycopg.connect(db_url, autocommit=True) as conn:
        song = conn.execute("INSERT INTO songs (tour_id, ref, title, duration_s, tempo)"
                            " SELECT tour_id, 'ecou', 'Ecou', 270, 'up' FROM concerts WHERE id = %s RETURNING id",
                            (cid,)).fetchone()[0]
        for t, reaction, n in ((0, 0.31, 12), (10, 0.62, 25), (2710, 0.96, 33)):
            conn.execute("INSERT INTO reaction_timeline (concert_id, t, song_id, reaction, n_sources, confidence)"
                         " VALUES (%s, %s, %s, %s, %s, 'high')", (cid, t, song, reaction, n))
        conn.execute("INSERT INTO reactions (concert_id, song_id, mean, peak, t_peak, n_clips, n_users, insufficient)"
                     " VALUES (%s, %s, 0.88, 0.96, 2710, 46, 33, false)", (cid, song))
    return str(cid)


def _checksum(db_url, concert):
    with psycopg.connect(db_url) as conn:
        return conn.execute(CHECKSUM, {"c": concert}).fetchone()[0]


def _login(client, role):
    return client.post("/api/auth/login", json={"email": ROLE_TO_EMAIL[role], "password": DEMO_PASSWORD})


def test_tc_tmi_23_demonstrative_concert_returns_409_and_keeps_its_curve(db_url, cluj):
    settings = Settings(database_url=db_url, demo_password=DEMO_PASSWORD, demo_mode=False)
    before = _checksum(db_url, cluj)

    async def scenario(_app, client: httpx.AsyncClient):
        assert (await _login(client, "tour_manager")).status_code == 200
        return await client.post(f"/api/concerts/{cluj}/recompute-reactions")

    resp = _run(_with_app(settings, scenario))
    assert resp.status_code == 409, resp.text
    assert _checksum(db_url, cluj) == before  # same curve, byte for byte
    with psycopg.connect(db_url) as conn:
        queued = conn.execute("SELECT count(*) FROM jobs WHERE concert_id = %s AND kind = 'recompute_reactions'",
                              (cluj,)).fetchone()[0]
    assert queued == 0  # nothing was even queued


def test_recompute_on_a_real_concert_queues_the_job(db_url, world):
    with psycopg.connect(db_url, autocommit=True) as conn:
        tour = conn.execute("SELECT tour_id FROM concerts WHERE id = %s", (world["concerts"]["ecou-cluj"],)).fetchone()[0]
        venue = conn.execute("SELECT venue_id FROM concerts WHERE id = %s", (world["concerts"]["ecou-cluj"],)).fetchone()[0]
        live = str(conn.execute(
            "INSERT INTO concerts (tour_id, venue_id, code, date, stage_time_local, status, data_label)"
            " VALUES (%s, %s, 'ecou-live-tc23', '2026-12-12', '20:00', 'today', 'real') RETURNING id",
            (tour, venue)).fetchone()[0])
    settings = Settings(database_url=db_url, demo_password=DEMO_PASSWORD, demo_mode=False)

    async def scenario(_app, client: httpx.AsyncClient):
        assert (await _login(client, "tour_manager")).status_code == 200
        return await client.post(f"/api/concerts/{live}/recompute-reactions")

    resp = _run(_with_app(settings, scenario))
    assert resp.status_code == 202, resp.text
    with psycopg.connect(db_url) as conn:
        kind, status = conn.execute("SELECT kind, status FROM jobs WHERE id = %s", (resp.json()["job_id"],)).fetchone()
    assert (kind, status) == ("recompute_reactions", "queued")


def test_reactions_endpoint_returns_timeline_and_songs_with_report_permissions(db_url, cluj):
    settings = Settings(database_url=db_url, demo_password=DEMO_PASSWORD, demo_mode=False)

    async def as_role(role):
        async def scenario(_app, client: httpx.AsyncClient):
            assert (await _login(client, role)).status_code == 200
            return await client.get(f"/api/concerts/{cluj}/reactions")
        return await _with_app(settings, scenario)

    for role in ("tour_manager", "artist", "label"):
        resp = _run(as_role(role))
        assert resp.status_code == 200, (role, resp.text)
        body = resp.json()
        assert [p["t"] for p in body["timeline"]] == [0.0, 10.0, 2710.0]
        assert body["timeline"][-1]["reaction"] == pytest.approx(0.96) and body["timeline"][-1]["confidence"] == "high"
        assert body["reactions"][0]["title"] == "Ecou" and body["reactions"][0]["t_peak"] == 2710.0
    for role in ("crew", "photographer"):
        assert _run(as_role(role)).status_code == 403, role

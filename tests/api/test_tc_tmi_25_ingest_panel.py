"""TC-TMI-25, TC-TMI-26 (hide part), TC-ROL-07 · TMI-13: processing panel, media list and moderation (10 §13-§14, 01 §7-§8).

The panel figures are checked against a concert built row by row below, so every number is known:

  7 files: fan A (clip, synced), fan B (clip, synced, no promo consent), fan C (photo, placed by time),
           fan D (clip, unplaced: sync_low_confidence), fan E (clip, failed: corrupt_file),
           fan F (clip without sound, placed by capture time), a photographer's clip (synced)
  -> 6 participating fans, 6 clips, 4 placed, 3 synced by sound (50 %), 1 photo placed, 2 errors
"""
import hashlib
import uuid

import httpx
import psycopg
import pytest

from app.config import Settings
from tests.api.test_auth_members import DEMO_PASSWORD, ROLE_TO_EMAIL, _run, _with_app, world  # noqa: F401  (fixtures)
from tests.support.db import db_url  # noqa: F401  (fixture)

pytestmark = pytest.mark.integration


def _fan(conn, concert, name):
    return conn.execute(
        "INSERT INTO fans (concert_id, token_hash, consent_processing_at, consent_promo, consent_version)"
        " VALUES (%s, %s, now(), true, 'v1') RETURNING id",
        (concert, hashlib.sha256(f"{name}-{uuid.uuid4()}".encode()).hexdigest())).fetchone()[0]


def _media(conn, concert, *, fan=None, user=None, source="fan", type_="video", status="placed", error=None,
           method=None, confidence=None, song=None, offset=None, consent=True, thumbs=False):
    return conn.execute(
        "INSERT INTO media (concert_id, fan_id, user_id, source, type, storage_key, sha256, mime, size_bytes, status,"
        " error, sync_method, sync_confidence, song_id, concert_offset_s, consent_promo, thumbs_prefix)"
        " VALUES (%s, %s, %s, %s, %s, %s, %s, 'video/mp4', 1, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
        (concert, fan, user, source, type_, f"raw/{uuid.uuid4()}", uuid.uuid4().hex, status, error, method,
         confidence, song, offset, consent, "derived/x/thumbs/" if thumbs else None)).fetchone()[0]


def _windows(conn, media, concert, start, count):
    for k in range(count):  # 2 s windows from `start`
        conn.execute("INSERT INTO media_windows (media_id, concert_id, t0, t1, concert_t0)"
                     " VALUES (%s, %s, %s, %s, %s)", (media, concert, 2 * k, 2 * k + 2, start + 2 * k))


@pytest.fixture(scope="module")
def live(db_url, world):
    with psycopg.connect(db_url, autocommit=True) as conn:
        cluj = world["concerts"]["ecou-cluj"]
        tour, venue = conn.execute("SELECT tour_id, venue_id FROM concerts WHERE id = %s", (cluj,)).fetchone()
        concert = conn.execute(
            "INSERT INTO concerts (tour_id, venue_id, code, date, stage_time_local, status, uploads_open, data_label)"
            " VALUES (%s, %s, 'ecou-demo-tc25', '2026-12-12', '20:00', 'today', true, 'real') RETURNING id",
            (tour, venue)).fetchone()[0]
        songs = {}
        for ref, start, length in (("live-1", 0, 70), ("live-2", 130, 60)):
            songs[ref] = conn.execute(
                "INSERT INTO songs (tour_id, ref, title, duration_s, tempo) VALUES (%s, %s, %s, %s, 'up') RETURNING id",
                (tour, ref, ref, length)).fetchone()[0]
            conn.execute("INSERT INTO setlist_performed (concert_id, position, song_id, start_t, end_t, source)"
                         " VALUES (%s, %s, %s, %s, %s, 'seed')",
                         (concert, 1 if ref == "live-1" else 2, songs[ref], start, start + length))
        s1 = songs["live-1"]
        a, b, c, d, e, f = (_fan(conn, concert, n) for n in "abcdef")
        ids = {"songs": {k: str(v) for k, v in songs.items()}}
        ids["a"] = _media(conn, concert, fan=a, method="audio_song", confidence=0.9, song=s1, offset=0, thumbs=True)
        _windows(conn, ids["a"], concert, 0, 10)  # 0-20 s
        ids["b"] = _media(conn, concert, fan=b, method="audio_song", confidence=0.8, song=s1, offset=10, consent=False)
        _windows(conn, ids["b"], concert, 10, 10)  # 10-30 s: overlaps A by 10 s
        ids["c"] = _media(conn, concert, fan=c, type_="photo", method="exif", confidence=0.7, song=s1, offset=40)
        conn.execute("INSERT INTO media_windows (media_id, concert_id, t0, t1, concert_t0) VALUES (%s, %s, 0, 0, 40)",
                     (ids["c"], concert))
        ids["d"] = _media(conn, concert, fan=d, status="unplaced", error="sync_low_confidence")
        ids["e"] = _media(conn, concert, fan=e, status="failed", error="corrupt_file")
        ids["f"] = _media(conn, concert, fan=f, method="exif", confidence=0.4, song=s1, offset=60)
        _windows(conn, ids["f"], concert, 60, 1)  # 60-62 s, no sound
        ids["pro"] = _media(conn, concert, user=world["role_users"]["photographer"], source="pro",
                            method="audio_song", confidence=0.95, song=s1, offset=50)
        _windows(conn, ids["pro"], concert, 50, 3)  # 50-56 s
        ids["concert"] = str(concert)
        return ids


def _call(db_url, role, method, path, **kwargs):
    settings = Settings(database_url=db_url, demo_password=DEMO_PASSWORD, demo_mode=False)

    async def scenario(_app, client: httpx.AsyncClient):
        if role:
            login = await client.post("/api/auth/login", json={"email": ROLE_TO_EMAIL[role], "password": DEMO_PASSWORD})
            assert login.status_code == 200, login.text
        return await client.request(method, path, **kwargs)

    return _run(_with_app(settings, scenario))


def test_tc_tmi_25_panel_numbers_match_the_database(db_url, live):
    resp = _call(db_url, "tour_manager", "GET", f"/api/concerts/{live['concert']}/ingest")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    fig = body["figures"]
    assert (fig["participants"], fig["files"]) == (6, 7)
    assert (fig["clips"], fig["clips_placed"], fig["clips_synced"], fig["synced_pct"]) == (6, 4, 3, 50.0)
    assert (fig["photos"], fig["photos_placed"]) == (1, 1)
    assert fig["errors"] == {"sync_low_confidence": 1, "corrupt_file": 1} and fig["errors_total"] == 2
    assert fig["by_status"] == {"placed": 5, "unplaced": 1, "failed": 1}
    assert (body["data_label"], body["status"], body["uploads_open"]) == ("real", "today", True)

    cov = {c["ref"]: c for c in body["coverage"]}
    # live-1: A, B (union 0-30 s = 30), photo C (0 s), pro 50-56 (6 s), F 60-62 (2 s): 5 participants, 38 s
    assert (cov["live-1"]["participants"], cov["live-1"]["covered_s"], cov["live-1"]["duration_s"]) == (5, 38.0, 70.0)
    assert (cov["live-2"]["participants"], cov["live-2"]["covered_s"]) == (0, 0.0)  # nobody filmed it
    assert [c["position"] for c in body["coverage"]] == [1, 2]
    assert (cov["live-2"]["start_t"], cov["live-2"]["end_t"]) == (130.0, 190.0)  # what the song-start form shows


def test_demonstrative_concert_panel_uses_demo_stats_and_says_so(db_url, world):
    with psycopg.connect(db_url, autocommit=True) as conn:
        tour, venue = conn.execute("SELECT tour_id, venue_id FROM concerts WHERE id = %s",
                                   (world["concerts"]["ecou-iasi"],)).fetchone()
        cid = conn.execute(
            "INSERT INTO concerts (tour_id, venue_id, code, date, stage_time_local, status, data_label, demo_stats)"
            " VALUES (%s, %s, 'ecou-cluj-tc25', '2027-02-27', '21:00', 'done', 'demonstrativ', %s) RETURNING id",
            (tour, venue, '{"participants": 186, "clips": 412, "photos": 960, "clips_placed": 389}')).fetchone()[0]
    body = _call(db_url, "tour_manager", "GET", f"/api/concerts/{cid}/ingest").json()
    assert body["data_label"] == "demonstrativ"
    fig = body["figures"]
    assert (fig["participants"], fig["clips"], fig["photos"], fig["synced_pct"]) == (186, 412, 960, 94.4)


@pytest.mark.parametrize("role,status", [("artist", 403), ("label", 403), ("crew", 403), ("photographer", 403),
                                         (None, 401)])
def test_ingest_panel_is_for_the_tour_manager_only(db_url, live, role, status):
    assert _call(db_url, role, "GET", f"/api/concerts/{live['concert']}/ingest").status_code == status


def test_tc_rol_07_artist_sees_only_media_with_the_optional_consent(db_url, live):
    path = f"/api/concerts/{live['concert']}/media"
    tm = _call(db_url, "tour_manager", "GET", path).json()
    artist = _call(db_url, "artist", "GET", path).json()
    assert tm["count"] == 7  # the tour manager moderates, so sees everything
    assert artist["count"] == 6 and live["b"] and str(live["b"]) not in {m["id"] for m in artist["media"]}
    assert all(m["consent_promo"] for m in artist["media"])
    for role in ("label", "crew", "photographer"):
        assert _call(db_url, role, "GET", path).status_code == 403, role
    assert _call(db_url, None, "GET", path).status_code == 401


def test_media_filters_and_no_storage_keys_leak(db_url, live):
    path = f"/api/concerts/{live['concert']}/media"
    placed = _call(db_url, "tour_manager", "GET", path, params={"status": "placed"}).json()
    assert placed["count"] == 5 and {m["status"] for m in placed["media"]} == {"placed"}
    assert _call(db_url, "tour_manager", "GET", path, params={"source": "pro"}).json()["count"] == 1
    song = live["songs"]["live-1"]
    assert _call(db_url, "tour_manager", "GET", path, params={"song_id": song}).json()["count"] == 5
    assert _call(db_url, "tour_manager", "GET", path, params={"status": "bogus"}).status_code == 422

    items = {m["id"]: m for m in _call(db_url, "tour_manager", "GET", path).json()["media"]}
    assert "X-Amz-Signature" in items[str(live["a"])]["preview_url"]  # presigned, 15 min
    assert items[str(live["b"])]["preview_url"] is None  # no thumbnail yet
    blob = str(items)
    assert "storage_key" not in blob and "raw/" not in blob and "derived/x" not in blob  # keys never leave the server
    assert items[str(live["d"])]["error"] == "sync_low_confidence"


def test_tc_tmi_26_hide_sets_the_flag_and_keeps_the_statistics(db_url, live):
    before = _call(db_url, "tour_manager", "GET", f"/api/concerts/{live['concert']}/ingest").json()["coverage"]
    resp = _call(db_url, "tour_manager", "PATCH", f"/api/media/{live['a']}", json={"hidden": True})
    assert resp.status_code == 200 and resp.json() == {"id": str(live["a"]), "hidden": True}
    with psycopg.connect(db_url) as conn:
        assert conn.execute("SELECT hidden FROM media WHERE id = %s", (live["a"],)).fetchone()[0] is True
    after = _call(db_url, "tour_manager", "GET", f"/api/concerts/{live['concert']}/ingest").json()["coverage"]
    assert after == before  # a hidden media stays in the statistics (01 §7)
    listed = {m["id"]: m for m in _call(db_url, "tour_manager", "GET",
                                        f"/api/concerts/{live['concert']}/media").json()["media"]}
    assert listed[str(live["a"])]["hidden"] is True
    unhide = _call(db_url, "tour_manager", "PATCH", f"/api/media/{live['a']}", json={"hidden": False})
    assert unhide.json()["hidden"] is False


@pytest.mark.parametrize("role,status", [("artist", 403), ("label", 403), ("crew", 403), (None, 401)])
def test_only_the_tour_manager_can_hide(db_url, live, role, status):
    assert _call(db_url, role, "PATCH", f"/api/media/{live['b']}", json={"hidden": True}).status_code == status
    with psycopg.connect(db_url) as conn:
        assert conn.execute("SELECT hidden FROM media WHERE id = %s", (live["b"],)).fetchone()[0] is False


def test_hide_unknown_media_and_bad_body(db_url, live):
    assert _call(db_url, "tour_manager", "PATCH", f"/api/media/{uuid.uuid4()}", json={"hidden": True}).status_code == 404
    assert _call(db_url, "tour_manager", "PATCH", f"/api/media/{live['b']}", json={"hidden": "maybe"}).status_code == 422

"""TC-TMI-17 · TMI-08: `PUT /api/concerts/{id}/performed` with new start_t values; placed media follow (10 §8.4)."""
import uuid

import httpx
import psycopg
import pytest

from tests.support.api import api_url  # noqa: F401  (fixture)
from tests.support.db import db_url, make_concert  # noqa: F401  (fixture)
from tests.support.session import member_headers

pytestmark = pytest.mark.integration


def _song(conn, concert, ref, duration):
    return str(conn.execute(
        "INSERT INTO songs (tour_id, ref, title, duration_s, tempo)"
        " SELECT tour_id, %s, %s, %s, 'up' FROM concerts WHERE id = %s RETURNING id",
        (ref, ref, duration, concert)).fetchone()[0])


def _media(conn, concert, song, method, offset_in_song, concert_offset, type_="video"):
    return str(conn.execute(
        "INSERT INTO media (concert_id, source, type, storage_key, sha256, mime, size_bytes, status, consent_promo,"
        " song_id, offset_in_song_s, concert_offset_s, sync_method, sync_confidence)"
        " VALUES (%s, 'fan', %s, 'k', 'h', 'video/mp4', 1, 'placed', true, %s, %s, %s, %s, 0.9) RETURNING id",
        (concert, type_, song, offset_in_song, concert_offset, method)).fetchone()[0])


@pytest.fixture
def concert(db_url):
    with psycopg.connect(db_url, autocommit=True) as conn:
        concert = make_concert(conn)
        live1, live2 = _song(conn, concert, "live-1", 215), _song(conn, concert, "live-2", 200)
        for pos, song, start in ((1, live1, 0), (2, live2, 275)):
            conn.execute("INSERT INTO setlist_performed (concert_id, position, song_id, start_t, end_t, source)"
                         " VALUES (%s, %s, %s, %s, %s + (SELECT duration_s FROM songs WHERE id = %s), 'seed')",
                         (concert, pos, song, start, start, song))
        clip = _media(conn, concert, live1, "audio_song", 41.2, 41.2)
        conn.execute("INSERT INTO media_windows (media_id, concert_id, t0, t1, concert_t0)"
                     " VALUES (%s, %s, 2, 4, 43.2)", (clip, concert))
        photo = _media(conn, concert, live1, "exif", 230.0, 230.0, type_="photo")  # captured at concert_t 230
        tour = conn.execute("SELECT tour_id FROM concerts WHERE id = %s", (concert,)).fetchone()[0]
        tm = member_headers(conn, tour)  # the endpoint is tour-manager only
    return {"id": concert, "live1": live1, "live2": live2, "clip": clip, "photo": photo, "tm": tm}


def test_tc_tmi_17_manual_starts_move_placed_media(db_url, api_url, concert):
    resp = httpx.put(f"{api_url}/api/concerts/{concert['id']}/performed", headers=concert["tm"], json={"songs": [
        {"position": 1, "song_id": concert["live1"], "start_t": 12.5},
        {"position": 2, "song_id": concert["live2"], "start_t": 228.0, "end_t": 430.0},
    ]})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert [(s["position"], s["start_t"], s["end_t"], s["source"]) for s in body["performed"]] == [
        (1, 12.5, 227.5, "manual"), (2, 228.0, 430.0, "manual")]

    with psycopg.connect(db_url) as conn:
        clip = conn.execute("SELECT offset_in_song_s, concert_offset_s FROM media WHERE id = %s",
                            (concert["clip"],)).fetchone()
        window = conn.execute("SELECT concert_t0 FROM media_windows WHERE media_id = %s",
                              (concert["clip"],)).fetchone()
        photo = conn.execute("SELECT song_id, offset_in_song_s, concert_offset_s FROM media WHERE id = %s",
                             (concert["photo"],)).fetchone()
        job = conn.execute("SELECT kind, status FROM jobs WHERE id = %s", (body["recompute_job_id"],)).fetchone()

    # synced by sound: same place in the song, concert_offset_s = start_t + offset_in_song_s
    assert (float(clip[0]), float(clip[1])) == (41.2, 53.7)
    assert float(window[0]) == 55.7
    # placed by capture time: same concert moment, now inside live-2 (starts at 228)
    assert (str(photo[0]), float(photo[1]), float(photo[2])) == (concert["live2"], 2.0, 230.0)
    assert job == ("recompute_reactions", "queued")


def test_unknown_concert_or_song(api_url, concert):
    song = {"position": 1, "song_id": concert["live1"], "start_t": 0}
    tm = concert["tm"]
    assert httpx.put(f"{api_url}/api/concerts/{uuid.uuid4()}/performed", headers=tm,
                     json={"songs": [song]}).status_code == 404
    bad = song | {"song_id": str(uuid.uuid4())}
    assert httpx.put(f"{api_url}/api/concerts/{concert['id']}/performed", headers=tm,
                     json={"songs": [bad]}).status_code == 422
    assert httpx.put(f"{api_url}/api/concerts/{concert['id']}/performed", headers=tm,
                     json={"songs": [song | {"end_t": 0}]}).status_code == 422

"""TC-SR-12 · SR-05: `GET /api/concerts/{id}/moments?t=` per role (20 §4.2, §8), on a live concert built below.

At the peak t = 2710 four clips exist: a fan with the optional consent (offset 2700), the persona `fara-promo`
without it (2705.5), a hidden clip and one that ended before the peak. A fifth starts after it.
Also the API side of TC-SR-08: Cluj is demonstrative, so it has no clips and says so.
"""
import hashlib
import uuid

import httpx
import psycopg
import pytest

from tests.support.api import api_url  # noqa: F401  (fixture)
from tests.support.db import db_url  # noqa: F401  (fixture)
from tests.support.report_data import cluj_world
from tests.support.session import member_headers

pytestmark = pytest.mark.integration
PEAK = 2710


def _clip(conn, concert, *, consent, offset, duration, hidden=False):
    fan = conn.execute(
        "INSERT INTO fans (concert_id, token_hash, consent_processing_at, consent_promo, consent_version)"
        " VALUES (%s, %s, now(), %s, 'v1') RETURNING id",
        (concert, hashlib.sha256(uuid.uuid4().bytes).hexdigest(), consent)).fetchone()[0]
    return str(conn.execute(
        "INSERT INTO media (concert_id, fan_id, source, type, storage_key, proxy_key, sha256, mime, size_bytes,"
        " status, consent_promo, hidden, concert_offset_s, duration_s, sync_method, sync_confidence)"
        " VALUES (%s, %s, 'fan', 'video', %s, %s, %s, 'video/mp4', 1, 'placed', %s, %s, %s, %s, 'audio_song', 0.9)"
        " RETURNING id", (concert, fan, f"raw/{uuid.uuid4()}", f"concerts/x/media/{uuid.uuid4()}/proxy.mp4",
                          uuid.uuid4().hex, consent, hidden, offset, duration)).fetchone()[0])


@pytest.fixture(scope="module")
def world(db_url):
    with psycopg.connect(db_url, autocommit=True) as conn:
        ids = cluj_world(conn)
        live = conn.execute(
            "INSERT INTO concerts (tour_id, venue_id, code, date, stage_time_local, status, data_label)"
            " SELECT tour_id, venue_id, 'ecou-demo', '2026-12-12', '20:00', 'done', 'real' FROM concerts"
            " WHERE id = %s RETURNING id", (ids["concerts"]["ecou-cluj"],)).fetchone()[0]
        ids["live"] = live
        ids["promo"] = _clip(conn, live, consent=True, offset=2700, duration=30)
        ids["fara_promo"] = _clip(conn, live, consent=False, offset=2705.5, duration=20)
        ids["hidden"] = _clip(conn, live, consent=True, offset=2690, duration=40, hidden=True)
        ids["ended"] = _clip(conn, live, consent=True, offset=2680, duration=30)  # 2680-2710: over at the peak
        ids["later"] = _clip(conn, live, consent=True, offset=2711, duration=30)
        ids["headers"] = {role: member_headers(conn, ids["tour"], role)
                          for role in ("tour_manager", "artist", "label", "crew")}
        return ids


def _get(api_url, world, role, concert=None):
    return httpx.get(f"{api_url}/api/concerts/{concert or world['live']}/moments", params={"t": PEAK},
                     headers=world["headers"][role])


def test_tc_sr_12_artist_gets_only_clips_with_the_optional_consent(api_url, world):
    body = _get(api_url, world, "artist").json()
    assert [c["media_id"] for c in body["clips"]] == [world["promo"]]


def test_tc_sr_12_tour_manager_gets_every_clip_started_at_the_peak(api_url, world):
    clips = _get(api_url, world, "tour_manager").json()["clips"]
    assert {c["media_id"] for c in clips} == {world["promo"], world["fara_promo"]}
    starts = {c["media_id"]: c["start_s"] for c in clips}
    assert starts == {world["promo"]: 10.0, world["fara_promo"]: 4.5}  # offset + start = the peak second exactly
    assert all(c["url"] for c in clips)


def test_tc_sr_12_label_and_crew_get_403(api_url, world):
    assert _get(api_url, world, "label").status_code == 403
    assert _get(api_url, world, "crew").status_code == 403


def test_tc_sr_08_demonstrative_concert_has_no_clips(api_url, world):
    body = _get(api_url, world, "tour_manager", world["concerts"]["ecou-cluj"]).json()
    assert body["clips"] == [] and body["message"] == "Datele demonstrative nu au clipuri"

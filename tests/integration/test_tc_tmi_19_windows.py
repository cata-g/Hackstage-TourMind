"""TC-TMI-19 · TMI-10: ingest_media writes 2 s windows for placed media, scores in [0, 1], quality formula (10 §9)."""
import math

import psycopg
import pytest

from tests.integration.test_tc_tmi_13_14_16_18_placement import (  # noqa: F401  (fixtures and helpers)
    _make_jpeg, _mux_video_with_audio, _upload_and_ingest, concert_env)
from tests.support.audio import make_clip, make_song
from tests.support.db import db_url  # noqa: F401  (fixture)

pytestmark = pytest.mark.integration

SCORES = ("blur", "shake", "exposure", "quality", "crowd_volume")


def _windows(db_url, media_id):
    with psycopg.connect(db_url) as conn:
        cur = conn.execute(
            "SELECT t0, t1, concert_t0, song_id, blur, shake, exposure, quality, crowd_volume"
            " FROM media_windows WHERE media_id = %s ORDER BY t0", (media_id,))
        return cur.fetchall(), conn.execute("SELECT analyzed_at FROM media WHERE id = %s", (media_id,)).fetchone()[0]


def test_tc_tmi_19_placed_clip_windows(db_url, concert_env):
    clip_y = make_clip(concert_env["song1_y"], 12.4, 9.0, seed=7)
    data = _mux_video_with_audio(concert_env["tmp"] / "w1.mov", clip_y, duration_s=9.0)
    media = _upload_and_ingest(db_url, concert_env["mc"], concert_id=concert_env["concert"], data=data,
                               ext=".mov", filename="w1.mov")
    assert media["status"] == "placed"

    rows, analyzed_at = _windows(db_url, media["id"])
    assert analyzed_at is not None
    assert len(rows) == math.ceil(9.0 / 2.0)
    assert [float(r[0]) for r in rows] == [0.0, 2.0, 4.0, 6.0, 8.0]
    assert float(rows[-1][1]) == pytest.approx(9.0, abs=0.1)  # the last window ends with the clip
    for t0, t1, concert_t0, song_id, *scores in rows:
        assert float(concert_t0) == pytest.approx(media["concert_offset_s"] + float(t0), abs=0.01)
        assert str(song_id) == concert_env["live1"]
        blur, shake, exposure, quality, crowd = scores
        assert all(v is not None and 0.0 <= v <= 1.0 for v in scores)
        assert quality == pytest.approx(0.5 * (1 - blur) + 0.3 * (1 - shake) + 0.2 * exposure, abs=0.001)


def test_unplaced_clip_gets_windows_without_a_concert_moment(db_url, concert_env):
    """Product decision (12.12): the aftermovie uses clips of any song, so unplaced clips get quality windows too;
    with no place on the concert axis they have no `concert_t0` and never count in the reactions."""
    unrelated = make_clip(make_song(seed=99, duration_s=60.0), 10.0, 9.0, seed=5)
    data = _mux_video_with_audio(concert_env["tmp"] / "w2.mp4", unrelated, duration_s=9.0)
    media = _upload_and_ingest(db_url, concert_env["mc"], concert_id=concert_env["concert"], data=data,
                               ext=".mp4", filename="w2.mp4")
    assert media["status"] == "unplaced"
    rows, analyzed_at = _windows(db_url, media["id"])
    assert rows and analyzed_at is not None
    assert all(concert_t0 is None and song_id is None for _, _, concert_t0, song_id, *_ in rows)
    assert all(row[7] is not None for row in rows)  # quality


def test_photo_gets_one_window_without_shake(db_url, concert_env):
    # 21:00:20 Bucharest = 20 s into the concert, inside live-1
    data = _make_jpeg(dt_original="2027:02:27 21:00:20")
    media = _upload_and_ingest(db_url, concert_env["mc"], concert_id=concert_env["concert"], data=data,
                               ext=".jpg", filename="p1.jpg")
    assert media["status"] == "placed"
    rows, analyzed_at = _windows(db_url, media["id"])
    assert analyzed_at is not None and len(rows) == 1
    t0, t1, concert_t0, song_id, blur, shake, exposure, quality, crowd = rows[0]
    assert (float(t0), float(t1)) == (0.0, 0.0) and float(concert_t0) == pytest.approx(20.0, abs=0.01)
    assert shake is None and crowd is None and 0 <= blur <= 1 and 0 <= quality <= 1
    assert quality == pytest.approx(0.5 * (1 - blur) + 0.3 + 0.2 * exposure, abs=0.001)


def test_scores_are_renormalised_when_more_media_arrive(db_url, concert_env):
    """All windows of the concert are rescored on the concert's percentiles after each ingest."""
    with psycopg.connect(db_url) as conn:
        before = conn.execute("SELECT count(*), min(crowd_volume), max(crowd_volume) FROM media_windows"
                              " WHERE concert_id = %s AND crowd_volume IS NOT NULL", (concert_env["concert"],)).fetchone()
        assert before[0] >= 5
        assert before[1] == pytest.approx(0.0, abs=1e-6) and before[2] == pytest.approx(1.0, abs=1e-6)  # p5 / p95 clamp

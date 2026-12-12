"""TC-TMI-22 · TMI-11: `recompute_reactions` on a real concert with synthetic windows (10 §10).

The real-footage version (ecou-demo) runs once testdata/footage exists (#12); the maths is the same.
"""
import hashlib
import uuid

import psycopg
import pytest
from tourmind_common import jobs

from tests.support.db import db_url, make_concert  # noqa: F401  (fixture)
from worker.handlers.reactions import recompute_reactions

pytestmark = pytest.mark.integration


def _song(conn, concert, ref, duration, start):
    song = conn.execute(
        "INSERT INTO songs (tour_id, ref, title, duration_s, tempo) SELECT tour_id, %s, %s, %s, 'up'"
        " FROM concerts WHERE id = %s RETURNING id", (ref, ref, duration, concert)).fetchone()[0]
    conn.execute("INSERT INTO setlist_performed (concert_id, position, song_id, start_t, end_t, source)"
                 " VALUES (%s, (SELECT count(*) + 1 FROM setlist_performed WHERE concert_id = %s), %s, %s, %s, 'seed')",
                 (concert, concert, song, start, start + duration))
    return str(song)


def _fan_clip(conn, concert, name, windows, *, hidden=False, sound=True):
    """A fan with one placed clip; `windows` are (concert_t0, crowd_volume) pairs of 2 s."""
    fan = conn.execute(
        "INSERT INTO fans (concert_id, token_hash, consent_processing_at, consent_promo, consent_version)"
        " VALUES (%s, %s, now(), true, 'v1') RETURNING id", (concert, hashlib.sha256(f"{name}-{uuid.uuid4()}".encode()).hexdigest())
    ).fetchone()[0]
    media = conn.execute(
        "INSERT INTO media (concert_id, fan_id, source, type, storage_key, sha256, mime, size_bytes, status,"
        " consent_promo, hidden, sync_method, sync_confidence)"
        " VALUES (%s, %s, 'fan', 'video', %s, %s, 'video/mp4', 1, 'placed', true, %s, 'audio_song', 0.9) RETURNING id",
        (concert, fan, f"k/{name}", name, hidden)).fetchone()[0]
    for t0, volume in windows:
        conn.execute("INSERT INTO media_windows (media_id, concert_id, t0, t1, concert_t0, crowd_volume)"
                     " VALUES (%s, %s, 0, 2, %s, %s)", (media, concert, t0, volume if sound else None))
    return str(fan)


def _run(db_url, monkeypatch, concert):
    monkeypatch.setenv("DATABASE_URL", db_url)
    with psycopg.connect(db_url, autocommit=True) as conn:
        job_id = jobs.enqueue(conn, "recompute_reactions", {}, concert_id=concert)
        assert jobs.run_once(conn, {"recompute_reactions": recompute_reactions})
        return conn.execute("SELECT status, error FROM jobs WHERE id = %s", (job_id,)).fetchone()


@pytest.fixture
def live(db_url):
    """live-1 (0-70 s) filmed by 6 fans, loudest in the chorus at 30-50 s; live-2 (130-190 s) by 2 fans."""
    with psycopg.connect(db_url, autocommit=True) as conn:
        concert = make_concert(conn)
        conn.execute("UPDATE concerts SET data_label = 'real' WHERE id = %s", (concert,))
        live1, live2 = _song(conn, concert, "live-1", 70, 0), _song(conn, concert, "live-2", 60, 130)
        fans = []
        for i in range(6):
            wins = [(float(t), 0.9 if 30 <= t < 50 else 0.3 + 0.01 * i) for t in range(0, 70, 2)]
            fans.append(_fan_clip(conn, concert, f"l1-{i}", wins, hidden=(i == 0)))  # one clip is hidden by the TM
        for i in range(2):
            fans.append(_fan_clip(conn, concert, f"l2-{i}", [(float(t), 0.4) for t in range(130, 190, 2)]))
    return {"id": concert, "live1": live1, "live2": live2}


def _read(db_url, concert):
    with psycopg.connect(db_url) as conn:
        timeline = conn.execute("SELECT t, song_id, reaction, n_sources, confidence FROM reaction_timeline"
                                " WHERE concert_id = %s ORDER BY t", (concert,)).fetchall()
        songs = {str(r[0]): r[1:] for r in conn.execute(
            "SELECT song_id, mean, peak, t_peak, n_clips, n_users, insufficient FROM reactions WHERE concert_id = %s",
            (concert,))}
    return timeline, songs


def test_tc_tmi_22_timeline_and_per_song_reactions(db_url, live, monkeypatch):
    assert _run(db_url, monkeypatch, live["id"]) == ("done", None)
    timeline, songs = _read(db_url, live["id"])

    assert [float(r[0]) for r in timeline] == [i * 10.0 for i in range(19)]  # every 10 s over the whole concert
    by_t = {float(r[0]): r for r in timeline}
    chorus = by_t[40.0]
    assert (chorus[3], chorus[4]) == (6, "high")  # 6 participants with sound; the hidden clip still counts
    assert chorus[2] > by_t[0.0][2] + 0.2  # the chorus is clearly hotter than the intro
    for t in (80.0, 100.0, 120.0):  # between the songs nobody filmed
        assert (str(by_t[t][1]), by_t[t][2], by_t[t][3], by_t[t][4]) == ("None", None, 0, "none")
    assert str(by_t[150.0][1]) == live["live2"] and by_t[150.0][4] == "low"  # 2 sources

    assert set(songs) == {live["live1"], live["live2"]}  # a row for every song played
    l1, l2 = songs[live["live1"]], songs[live["live2"]]
    assert (l1[4], l1[5]) == (6, False)  # n_users, insufficient
    assert l1[3] == 6  # n_clips
    assert float(l1[2]) in (30.0, 40.0)  # t_peak: inside the chorus
    assert (l2[4], l2[5]) == (2, True)  # live-2: 2 participants -> insufficient


def test_rerun_replaces_rows_and_deleted_media_drop_out(db_url, live, monkeypatch):
    _run(db_url, monkeypatch, live["id"])
    first = _read(db_url, live["id"])
    _run(db_url, monkeypatch, live["id"])
    assert _read(db_url, live["id"]) == first  # idempotent: no duplicates, same values

    with psycopg.connect(db_url, autocommit=True) as conn:  # a fan deletes their material (01 §5)
        conn.execute("DELETE FROM media WHERE fan_id = (SELECT id FROM fans WHERE concert_id = %s"
                     " ORDER BY created_at LIMIT 1)", (live["id"],))
    _run(db_url, monkeypatch, live["id"])
    _, songs = _read(db_url, live["id"])
    assert songs[live["live1"]][4] == 5  # one participant fewer


def test_soundless_clips_do_not_count_as_sources(db_url, live, monkeypatch):
    with psycopg.connect(db_url, autocommit=True) as conn:
        _fan_clip(conn, live["id"], "mute", [(float(t), 0.0) for t in range(30, 50, 2)], sound=False)
    _run(db_url, monkeypatch, live["id"])
    timeline, songs = _read(db_url, live["id"])
    assert {float(r[0]): r for r in timeline}[40.0][3] == 6  # the soundless clip adds no source
    assert songs[live["live1"]][4] == 7  # ...but its owner is a participant at the song


def test_demonstrative_concert_is_left_alone(db_url, monkeypatch):
    with psycopg.connect(db_url, autocommit=True) as conn:
        concert = make_concert(conn)  # make_concert creates a 'demonstrativ' concert
        song = _song(conn, concert, "ecou", 100, 0)
        conn.execute("INSERT INTO reaction_timeline (concert_id, t, reaction, n_sources, confidence)"
                     " VALUES (%s, 0, 0.5, 4, 'medium')", (concert,))
    assert _run(db_url, monkeypatch, concert) == ("done", None)
    timeline, songs = _read(db_url, concert)
    assert len(timeline) == 1 and songs == {} and song  # the seeded curve is untouched

"""TC-TMI-01, TC-TMI-02 · TMI-01: reference upload → analyze_song → analysis.json, sync features, songs row (10 §5)."""
import io
import json
import os

import httpx
import psycopg
import pytest
import soundfile as sf
from tourmind_common import jobs, keys
from tourmind_common.storage import client_from_env

from tests.support.api import api_url  # noqa: F401  (fixture)
from tests.support.audio import SR, make_song
from tests.support.db import db_url, make_concert  # noqa: F401  (fixture)
from tests.support.session import member_headers
from worker.handlers.songs import analyze_song
from worker.memory.features import SyncFeatures

pytestmark = pytest.mark.integration

SECTIONS = {"sections": [{"start": 0.0, "end": 10.0, "label": "intro"},
                         {"start": 10.0, "end": 30.0, "label": "chorus"},
                         {"start": 30.0, "end": 40.0, "label": "outro"}]}


@pytest.fixture
def env(db_url, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("ALLIN1_ENABLED", "0")  # simulated: allin1 not available (10 §18)
    mc = client_from_env()
    if not mc.bucket_exists("reference"):
        mc.make_bucket("reference")
    return mc


def _song(db_url, ref):
    with psycopg.connect(db_url, autocommit=True) as conn:
        concert = make_concert(conn)
        song = conn.execute("INSERT INTO songs (tour_id, ref, title, duration_s, tempo)"
                            " SELECT tour_id, %s, %s, 40, 'up' FROM concerts WHERE id = %s RETURNING id",
                            (ref, ref, concert)).fetchone()[0]
        tour = conn.execute("SELECT tour_id FROM songs WHERE id = %s", (song,)).fetchone()[0]
    return str(song), str(tour)


def _tm(db_url, tour) -> dict:
    """Session of a tour manager of that tour (the endpoint is tour-manager only)."""
    with psycopg.connect(db_url, autocommit=True) as conn:
        return member_headers(conn, tour)


def _wav(seed=1) -> bytes:
    buf = io.BytesIO()
    sf.write(buf, make_song(seed=seed, duration_s=40.0), SR, format="WAV")
    return buf.getvalue()


def _run_job(db_url, job_id):
    with psycopg.connect(db_url, autocommit=True) as conn:
        assert jobs.run_once(conn, {"analyze_song": analyze_song})
        return conn.execute("SELECT status, error FROM jobs WHERE id = %s", (job_id,)).fetchone()


def _json(mc, key):
    resp = mc.get_object("reference", key)
    try:
        return json.loads(resp.read())
    finally:
        resp.close()
        resp.release_conn()


def test_tc_tmi_01_manual_sections(db_url, api_url, env, tmp_path):
    song, tour = _song(db_url, "live-1")
    resp = httpx.post(f"{api_url}/api/songs/{song}/reference", timeout=30, headers=_tm(db_url, tour),
                      files={"file": ("live-1.wav", _wav(), "audio/wav"),
                             "sections": ("live-1.sections.json", json.dumps(SECTIONS), "application/json")})
    assert resp.status_code == 202, resp.text
    assert _run_job(db_url, resp.json()["job_id"]) == ("done", None)

    analysis = _json(env, keys.song_analysis_key(tour, song))
    assert {"bpm", "beats", "downbeats", "sections"} <= analysis.keys()
    assert analysis["beats"] and analysis["downbeats"]
    assert analysis["sections"] == SECTIONS["sections"] and analysis["sections_source"] == "manual"
    with psycopg.connect(db_url) as conn:
        bpm, analysis_key, source, audio_key = conn.execute(
            "SELECT bpm, analysis_key, sections_source, reference_audio_key FROM songs WHERE id = %s",
            (song,)).fetchone()
    assert bpm is not None and analysis_key == keys.song_analysis_key(tour, song) and source == "manual"
    assert audio_key == keys.song_reference_key(tour, song)
    env.fget_object("reference", keys.song_sync_key(tour, song), str(tmp_path / "s.npz"))
    assert SyncFeatures.load(tmp_path / "s.npz").frames > 1000  # ~40 s at hop 512


def test_tc_tmi_02_no_allin1_no_manual_sections(db_url, api_url, env):
    song, tour = _song(db_url, "live-2")
    resp = httpx.post(f"{api_url}/api/songs/{song}/reference", timeout=30, headers=_tm(db_url, tour),
                      files={"file": ("live-2.wav", _wav(seed=2), "audio/wav")})
    assert resp.status_code == 202, resp.text
    assert _run_job(db_url, resp.json()["job_id"]) == ("done", None)

    analysis = _json(env, keys.song_analysis_key(tour, song))
    assert analysis["beats"] and analysis["sections"] == [] and analysis["sections_source"] is None
    assert any("sections left empty" in n for n in analysis["notes"])


def test_non_wav_and_unknown_song(db_url, api_url, env):
    song, tour = _song(db_url, "x")
    tm = _tm(db_url, tour)
    assert httpx.post(f"{api_url}/api/songs/{song}/reference", headers=tm,
                      files={"file": ("x.wav", b"%PDF-1.7 not audio", "audio/wav")}).status_code == 415
    assert httpx.post(f"{api_url}/api/songs/00000000-0000-0000-0000-000000000000/reference", headers=tm,
                      files={"file": ("x.wav", _wav(), "audio/wav")}).status_code == 404

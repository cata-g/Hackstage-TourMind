"""TC-TMM-19, TC-TMM-20 · TMM-10, TMM-11: official results through the whole pipeline (11 §3-§10).

Synthetic phone clips are ingested by `ingest_media` (sync, signals), then `montage_tour` builds the aftermovie and the
teaser: graph → director (rule-based without an API key) → EDL → cuts from the originals → audio → render.
`test_*_render_stub` swaps only the Remotion call, so it runs in CI; the `render` tests use the real service and are
skipped without a Chrome Headless Shell (REMOTION_BROWSER_EXECUTABLE), like tests/integration/test_tc_tmm_render_e2e.py.
"""
from __future__ import annotations

import hashlib
import io
import os
import shutil
import socket
import subprocess
import time
import urllib.request
import uuid
from pathlib import Path

import numpy as np
import psycopg
import pytest
import soundfile as sf
from tourmind_common import jobs, keys
from tourmind_common.storage import client_from_env

from montage import pipeline, render_client
from montage.tools import bin_path, probe
from tests.support.audio import SR, make_clip, make_song
from tests.support.db import db_url  # noqa: F401  (fixture)
from worker.handlers.media import ingest_media
from worker.handlers.montage import run_montage_tour
from worker.handlers.songs import analyze_song

pytestmark = pytest.mark.integration

REPO = Path(__file__).resolve().parents[2]
VIDEO_DIR = REPO / "services" / "video"
SOUNDTRACK_S = 170.0  # between 150 and 210 s: the aftermovie plays it in full (11 §5.4)
N_FANS = 12


def _video(path: Path, y: np.ndarray, seconds: float, colour: str) -> bytes:
    wav = path.with_suffix(".wav")
    sf.write(str(wav), y, SR)
    subprocess.run([bin_path("ffmpeg"), "-v", "error", "-y", "-f", "lavfi", "-i",
                    f"testsrc2=size=640x360:rate=30:duration={seconds},hue=h={colour}", "-i", str(wav),
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
                    str(path)], check=True)
    wav.unlink()
    return path.read_bytes()


@pytest.fixture(scope="module")
def concert(db_url, tmp_path_factory):
    """A real concert: the soundtrack song (170 s) then a second song, filmed by 12 fans with promo consent."""
    mc = client_from_env()
    for bucket in ("raw", "derived", "reference", "renders", "assets"):
        if not mc.bucket_exists(bucket):
            mc.make_bucket(bucket)
    patch = pytest.MonkeyPatch()
    patch.setenv("DATABASE_URL", db_url)
    patch.setenv("ALLIN1_ENABLED", "0")
    tmp = tmp_path_factory.mktemp("official")
    anthem, second = make_song(seed=31, duration_s=SOUNDTRACK_S), make_song(seed=32, duration_s=60.0)

    with psycopg.connect(db_url, autocommit=True) as conn:
        tour = conn.execute("INSERT INTO tours (name, artist_name) VALUES ('Ecou', 'Artist X') RETURNING id").fetchone()[0]
        venue = conn.execute("INSERT INTO venues (name, city, capacity_total, data_label) VALUES ('Sala Live',"
                             " 'București', 500, 'real') RETURNING id").fetchone()[0]
        concert = conn.execute(
            "INSERT INTO concerts (tour_id, venue_id, code, date, stage_time_local, timezone, status, uploads_open,"
            " data_label) VALUES (%s, %s, %s, '2026-12-12', '20:00', 'Europe/Bucharest', 'done', true, 'real')"
            " RETURNING id", (tour, venue, f"demo-{uuid.uuid4().hex[:6]}")).fetchone()[0]
        nxt = conn.execute(
            "INSERT INTO concerts (tour_id, venue_id, code, date, stage_time_local, status, data_label)"
            " VALUES (%s, %s, %s, '2027-03-20', '21:00', 'planned', 'demonstrativ') RETURNING id",
            (tour, venue, f"brasov-{uuid.uuid4().hex[:6]}")).fetchone()[0]
        songs = {}
        for ref, y in (("live-1", anthem), ("live-2", second)):
            sid = conn.execute("INSERT INTO songs (tour_id, ref, title, duration_s, tempo) VALUES (%s, %s, %s, %s, 'up')"
                               " RETURNING id", (tour, ref, ref.title(), len(y) / SR)).fetchone()[0]
            buf = io.BytesIO()
            sf.write(buf, y, SR, format="WAV")
            key = keys.song_reference_key(tour, sid)
            mc.put_object("reference", key, io.BytesIO(buf.getvalue()), length=len(buf.getvalue()))
            conn.execute("UPDATE songs SET reference_audio_key = %s WHERE id = %s", (key, sid))
            jobs.enqueue(conn, "analyze_song", {"song_id": str(sid)})
            assert jobs.run_once(conn, {"analyze_song": analyze_song})
            songs[ref] = str(sid)
        conn.execute("UPDATE tours SET aftermovie_song_id = %s WHERE id = %s", (songs["live-1"], tour))
        conn.execute("INSERT INTO setlist (concert_id, position, song_id, is_encore) VALUES (%s, 1, %s, false),"
                     " (%s, 2, %s, false)", (concert, songs["live-1"], concert, songs["live-2"]))

        # 12 fans, each with one 22 s clip spread over the soundtrack song; three more over a chorus-like peak
        rng = np.random.default_rng(5)
        for i in range(N_FANS):
            start = float(min(SOUNDTRACK_S - 23, i * 12.5 + rng.uniform(0, 2)))
            path = tmp / f"fan{i}.mp4"
            clip = make_clip(anthem, start, 22.0, seed=100 + i)
            data = _video(path, clip, 22.0, str(30 * i))
            fan = conn.execute(
                "INSERT INTO fans (concert_id, token_hash, consent_processing_at, consent_promo, consent_version)"
                " VALUES (%s, %s, now(), true, 'v1') RETURNING id",
                (concert, hashlib.sha256(f"{concert}-{i}".encode()).hexdigest())).fetchone()[0]
            media = uuid.uuid4()
            key = keys.media_raw_key(concert, media, ".mp4")
            mc.put_object("raw", key, io.BytesIO(data), length=len(data))
            conn.execute(
                "INSERT INTO media (id, concert_id, fan_id, source, type, storage_key, sha256, mime, size_bytes,"
                " original_filename, status, consent_promo) VALUES (%s, %s, %s, 'fan', 'video', %s, %s, 'video/mp4',"
                " %s, %s, 'uploaded', true)",
                (media, concert, fan, key, hashlib.sha256(data).hexdigest(), len(data), path.name))
            jobs.enqueue(conn, "ingest_media", {"media_id": str(media)}, concert_id=concert)
            assert jobs.run_once(conn, {"ingest_media": ingest_media})
        # the real use case: most footage is from other songs (no studio version uploaded: unplaced) and photos have
        # no capture time (downloaded, sent over WhatsApp): the aftermovie must still use them all
        other_song = make_song(seed=77, duration_s=90.0)
        extra = []
        for i in range(4):
            path = tmp / f"other{i}.mp4"
            extra.append((path.name, _video(path, make_clip(other_song, 10.0 + 15 * i, 14.0, seed=200 + i), 14.0,
                                            str(200 + 20 * i)), "video/mp4", ".mp4"))
        from PIL import Image
        for i in range(3):
            buf = io.BytesIO()
            Image.new("RGB", (800, 600), (40 + 60 * i, 90, 160)).save(buf, format="JPEG")  # no EXIF date
            extra.append((f"whatsapp{i}.jpg", buf.getvalue(), "image/jpeg", ".jpg"))
        for name, data, mime, ext in extra:
            media = uuid.uuid4()
            key = keys.media_raw_key(concert, media, ext)
            mc.put_object("raw", key, io.BytesIO(data), length=len(data))
            conn.execute(
                "INSERT INTO media (id, concert_id, source, type, storage_key, sha256, mime, size_bytes,"
                " original_filename, status, consent_promo) VALUES (%s, %s, 'team', %s, %s, %s, %s, %s, %s,"
                " 'uploaded', true)", (media, concert, "photo" if ext == ".jpg" else "video", key,
                                       hashlib.sha256(data).hexdigest(), mime, len(data), name))
            jobs.enqueue(conn, "ingest_media", {"media_id": str(media)}, concert_id=concert)
            assert jobs.run_once(conn, {"ingest_media": ingest_media})
        placed = conn.execute("SELECT count(*) FROM media WHERE concert_id = %s AND status = 'placed'"
                              " AND sync_confidence >= 0.6", (concert,)).fetchone()[0]
        unplaced = {str(r[0]) for r in conn.execute(
            "SELECT id FROM media WHERE concert_id = %s AND status = 'unplaced'", (concert,))}
    yield {"concert": str(concert), "next": str(nxt), "tour": str(tour), "songs": songs, "mc": mc, "placed": placed,
           "unplaced": unplaced}
    patch.undo()


def _probe(mc, key: str, tmp: Path) -> dict:
    local = tmp / Path(key).name
    mc.fget_object("renders", key, str(local))
    return probe(local)


def _render_stub(monkeypatch, tmp_path):
    """Replaces only the Remotion call: writes a 1-frame MP4 of the asked size, as the service would upload."""
    calls = []

    def fake(kind, props, output_key, **_kw):
        calls.append({"kind": kind, "props": props, "output_key": output_key})
        bucket, key = output_key.split("/", 1)
        out = tmp_path / f"stub_{len(calls)}.mp4"
        subprocess.run([bin_path("ffmpeg"), "-v", "error", "-y", "-f", "lavfi", "-i",
                        f"color=c=black:s={props['width']}x{props['height']}:d=1", "-c:v", "libx264", str(out)],
                       check=True)
        client_from_env().fput_object(bucket, key, str(out), content_type="video/mp4")
        total = sum(s["duration_frames"] for s in props["shots"])
        return {"key": key, "duration_s": props["audio"]["duration_s"], "width": props["width"],
                "height": props["height"], "frames": total}

    monkeypatch.setattr(render_client, "render", fake)
    return calls


def test_pipeline_places_the_footage_first(concert):
    assert concert["placed"] >= N_FANS - 1  # synthetic clips must sync, or nothing below is meaningful


def test_tc_tmm_19_20_official_results_render_stub(db_url, concert, monkeypatch, tmp_path):
    calls = _render_stub(monkeypatch, tmp_path)
    with psycopg.connect(db_url, autocommit=True) as conn:
        outcome = run_montage_tour(conn, concert["mc"], concert_id=concert["concert"], kinds=["aftermovie", "teaser"],
                                   render_ids={}, target_concert_id=None, llm=None)
        rows = {r[0]: r[1:] for r in conn.execute(
            "SELECT r.kind, r.status, r.error, r.width, r.height, r.duration_s, r.target_concert_id, e.json,"
            " e.fallback_used FROM renders r LEFT JOIN edl e ON e.id = r.edl_id WHERE r.concert_id = %s",
            (concert["concert"],))}
    assert outcome["aftermovie"] == "ready", outcome
    status, error, w, h, dur, _target, edl, fallback = rows["aftermovie"]
    assert (status, error, w, h) == ("draft", None, 1920, 1080)  # 11 §12: official results wait for approval
    assert 150 <= float(dur) <= 210 and edl["audio"]["source"] == "soundtrack"
    assert fallback is True  # no API key in tests: the rule-based variant directed it
    used = {s["media_id"] for s in edl["shots"]}
    assert len(concert["unplaced"]) == 7  # the 4 clips of other songs and the 3 photos without a date
    assert used & concert["unplaced"], "unplaced clips and photos must reach the aftermovie"
    assert any(s["kind"] == "photo" for s in edl["shots"])
    print(f"aftermovie: {len(edl['shots'])} shots from {len(used)} distinct files"
          f" ({len(used & concert['unplaced'])} unplaced)")
    props = next(c["props"] for c in calls if c["props"]["width"] == 1920)
    assert props["audio"]["duration_s"] == pytest.approx(float(dur))
    assert all(s["src_key"].startswith("renders/") for s in props["shots"] if s["kind"] == "video")
    left = [o.object_name for o in concert["mc"].list_objects("renders", prefix=f"concerts/{concert['concert']}/cuts/",
                                                              recursive=True)]
    assert left == []  # intermediate cuts are deleted (11 §10.8)

    if outcome["teaser"] == "ready":  # needs a moment of the night with >= 3 sources (11 §5.3)
        t_status, _, tw, th, tdur, target, tedl, _ = rows["teaser"]
        assert (t_status, tw, th, str(target)) == ("draft", 1080, 1920, concert["next"])
        assert tedl["cards"]["outro"]["lines"][0].endswith("20.03.2027")
    else:
        assert rows["teaser"][0] == "failed" and rows["teaser"][1], "a failed teaser must say why"


def test_failed_result_does_not_stop_the_others(db_url, concert, monkeypatch, tmp_path):
    _render_stub(monkeypatch, tmp_path)
    with psycopg.connect(db_url, autocommit=True) as conn:
        conn.execute("UPDATE tours SET aftermovie_song_id = NULL WHERE id = %s", (concert["tour"],))
        try:
            outcome = run_montage_tour(conn, concert["mc"], concert_id=concert["concert"],
                                       kinds=["aftermovie", "teaser"], render_ids={}, target_concert_id=None, llm=None)
        finally:
            conn.execute("UPDATE tours SET aftermovie_song_id = %s WHERE id = %s", (concert["songs"]["live-1"],
                                                                                  concert["tour"]))
    assert outcome["aftermovie"].startswith("no_soundtrack")
    assert outcome["teaser"] != outcome["aftermovie"]  # the teaser was still attempted on its own


# --- the real render service ------------------------------------------------------------------------------------

CHROME = os.environ.get("REMOTION_BROWSER_EXECUTABLE")
needs_render = pytest.mark.skipif(
    not CHROME or not Path(CHROME).is_file() or not (VIDEO_DIR / "node_modules" / "remotion").is_dir(),
    reason="needs REMOTION_BROWSER_EXECUTABLE and `npm ci` in services/video")


@pytest.fixture(scope="module")
def video_service(tmp_path_factory):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    log = (tmp_path_factory.mktemp("video") / "service.log").open("w")
    env = {**os.environ, "PORT": str(port), "FFMPEG_BIN": bin_path("ffmpeg"), "FFPROBE_BIN": bin_path("ffprobe")}
    proc = subprocess.Popen([shutil.which("node") or "node", "server.js"], cwd=VIDEO_DIR, env=env, stdout=log,
                            stderr=subprocess.STDOUT)
    base = f"http://127.0.0.1:{port}"
    for _ in range(60):
        try:
            urllib.request.urlopen(f"{base}/health", timeout=1).read()
            break
        except OSError:
            time.sleep(0.25)
    else:
        proc.kill()
        pytest.fail("the video service did not start")
    yield base
    proc.terminate()
    proc.wait(10)
    log.close()


@pytest.mark.render
@needs_render
def test_tc_tmm_19_aftermovie_real_render(db_url, concert, video_service, monkeypatch, tmp_path):
    monkeypatch.setenv("VIDEO_SERVICE_URL", video_service)
    started = time.monotonic()
    with psycopg.connect(db_url, autocommit=True) as conn:
        outcome = run_montage_tour(conn, concert["mc"], concert_id=concert["concert"], kinds=["aftermovie"],
                                   render_ids={}, target_concert_id=None, llm=None)
        key, dur = conn.execute("SELECT storage_key, duration_s FROM renders WHERE concert_id = %s AND kind ="
                                " 'aftermovie' AND status = 'draft' ORDER BY created_at DESC LIMIT 1",
                                (concert["concert"],)).fetchone()
    elapsed = time.monotonic() - started
    assert outcome == {"aftermovie": "ready"}, outcome
    info = _probe(concert["mc"], key, tmp_path)
    video = next(s for s in info["streams"] if s["codec_type"] == "video")
    audio = next(s for s in info["streams"] if s["codec_type"] == "audio")
    assert (video["codec_name"], video["width"], video["height"]) == ("h264", 1920, 1080)
    assert audio["codec_name"] == "aac"
    assert 150 <= float(info["format"]["duration"]) <= 211 and float(dur) >= 150
    assert "creation_time" not in info["format"].get("tags", {})  # TC-TMM-18
    print(f"\nTC-TMM-19: aftermovie of {float(info['format']['duration']):.0f} s rendered in {elapsed:.0f} s")

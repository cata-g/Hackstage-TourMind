"""TC-TMI-13, TC-TMI-14, TC-TMI-16, TC-TMI-18 · TMI-07, TMI-09 (I, P0): ingest_media audio sync & capture-time placement."""
from __future__ import annotations

import hashlib
import io
import shutil
import subprocess
import uuid
from pathlib import Path

import numpy as np
import psycopg
import pytest
import soundfile as sf
from PIL import Image
from tourmind_common import jobs, keys
from tourmind_common.storage import client_from_env

from tests.support.audio import SR, make_clip, make_song
from tests.support.db import db_url  # noqa: F401  (fixture)
from worker.handlers.media import ingest_media
from worker.handlers.songs import analyze_song

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def concert_env(db_url, tmp_path_factory):
    """Sets up a 'real' concert (2027-02-27 21:00 Bucharest) with 2 analyzed reference songs in the setlist."""
    mc = client_from_env()
    for bucket in ("raw", "derived", "reference"):
        if not mc.bucket_exists(bucket):
            mc.make_bucket(bucket)

    old_db = pytest.MonkeyPatch()
    old_db.setenv("DATABASE_URL", db_url)
    old_db.setenv("ALLIN1_ENABLED", "0")

    song1_y = make_song(seed=10, duration_s=70.0)
    song2_y = make_song(seed=20, duration_s=60.0)

    with psycopg.connect(db_url, autocommit=True) as conn:
        tour = str(conn.execute("INSERT INTO tours (name, artist_name) VALUES ('Ecou', 'Artist X') RETURNING id").fetchone()[0])
        venue = str(conn.execute(
            "INSERT INTO venues (name, city, capacity_total, data_label) VALUES ('Sala Live', 'Bucuresti', 500, 'real') RETURNING id",
        ).fetchone()[0])
        concert = str(conn.execute(
            """INSERT INTO concerts (tour_id, venue_id, code, date, stage_time_local, timezone, status, uploads_open, data_label)
               VALUES (%s, %s, %s, '2027-02-27', '21:00', 'Europe/Bucharest', 'today', true, 'real')
               RETURNING id""",
            (tour, venue, f"ecou-demo-{uuid.uuid4().hex[:6]}"),
        ).fetchone()[0])

        live1 = str(conn.execute(
            "INSERT INTO songs (tour_id, ref, title, duration_s, tempo) VALUES (%s, 'live-1', 'Live 1', 70, 'up') RETURNING id",
            (tour,),
        ).fetchone()[0])
        live2 = str(conn.execute(
            "INSERT INTO songs (tour_id, ref, title, duration_s, tempo) VALUES (%s, 'live-2', 'Live 2', 60, 'up') RETURNING id",
            (tour,),
        ).fetchone()[0])

        # Planned setlist only -> ingest_media bootstraps setlist_performed ('order': live-1 [0, 70], live-2 [130, 190])
        conn.execute("INSERT INTO setlist (concert_id, position, song_id, is_encore) VALUES (%s, 1, %s, false), (%s, 2, %s, false)",
                     (concert, live1, concert, live2))

        for song_id, y in ((live1, song1_y), (live2, song2_y)):
            buf = io.BytesIO()
            sf.write(buf, y, SR, format="WAV")
            wav_bytes = buf.getvalue()
            ref_key = keys.song_reference_key(tour, song_id)
            mc.put_object("reference", ref_key, io.BytesIO(wav_bytes), length=len(wav_bytes), content_type="audio/wav")
            conn.execute("UPDATE songs SET reference_audio_key = %s WHERE id = %s", (ref_key, song_id))
            jobs.enqueue(conn, "analyze_song", {"song_id": song_id})
            assert jobs.run_once(conn, {"analyze_song": analyze_song})

    try:
        yield {
            "mc": mc,
            "tour": tour,
            "concert": concert,
            "live1": live1,
            "live2": live2,
            "song1_y": song1_y,
            "song2_y": song2_y,
            "tmp": tmp_path_factory.mktemp("placement_media"),
        }
    finally:
        old_db.undo()


def _mux_video_with_audio(out_path: Path, audio_y: np.ndarray | None, *,
                          duration_s: float, creationdate: str | None = None,
                          silent_track: bool = False) -> bytes:
    ffmpeg = shutil.which("ffmpeg")
    assert ffmpeg
    cmd = [
        ffmpeg, "-v", "error", "-y",
        "-f", "lavfi", "-i", f"testsrc=size=320x240:rate=24:duration={duration_s}",
    ]
    wav_tmp = out_path.with_suffix(".tmp.wav")
    if audio_y is not None:
        sf.write(str(wav_tmp), audio_y, SR, format="WAV")
        cmd += ["-i", str(wav_tmp), "-c:a", "aac", "-b:a", "128k"]
    elif silent_track:
        cmd += ["-f", "lavfi", "-i", f"anullsrc=r=44100:cl=mono", "-t", str(duration_s), "-c:a", "aac"]
    else:
        cmd += ["-an"]

    cmd += ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-movflags", "+use_metadata_tags", "-shortest"]
    if creationdate:
        cmd += ["-metadata", f"com.apple.quicktime.creationdate={creationdate}"]
    cmd.append(str(out_path))
    subprocess.run(cmd, check=True)
    if wav_tmp.exists():
        wav_tmp.unlink()
    return out_path.read_bytes()


def _make_jpeg(*, dt_original: str | None, offset: str | None = "+02:00") -> bytes:
    img = Image.new("RGB", (400, 300), (90, 140, 210))
    buf = io.BytesIO()
    if dt_original is None:
        img.save(buf, format="JPEG")
        return buf.getvalue()
    exif = Image.Exif()
    exif[0x010F] = "Apple"
    exif[0x0110] = "iPhone 15"
    ifd = {0x9003: dt_original}
    if offset:
        ifd[0x9011] = offset
    exif[0x8769] = ifd
    img.save(buf, format="JPEG", exif=exif.tobytes())
    return buf.getvalue()


def _upload_and_ingest(db_url: str, mc, *, concert_id: str, data: bytes, ext: str, filename: str) -> dict:
    media_id = str(uuid.uuid4())
    storage_key = keys.media_raw_key(concert_id, media_id, ext)
    mc.put_object("raw", storage_key, io.BytesIO(data), length=len(data), content_type="application/octet-stream")
    with psycopg.connect(db_url, autocommit=True) as conn:
        conn.execute(
            """INSERT INTO media (id, concert_id, source, type, storage_key, sha256, mime, size_bytes,
                                  original_filename, status, consent_promo)
               VALUES (%s, %s, 'fan', 'video', %s, %s, 'application/octet-stream', %s, %s, 'uploaded', true)""",
            (media_id, concert_id, storage_key, hashlib.sha256(data).hexdigest(), len(data), filename),
        )
        job_id = jobs.enqueue(conn, "ingest_media", {"media_id": media_id}, concert_id=concert_id)
        assert jobs.run_once(conn, {"ingest_media": ingest_media})
        j_status, j_err = conn.execute("SELECT status, error FROM jobs WHERE id = %s", (job_id,)).fetchone()
        assert (j_status, j_err) == ("done", None)
        row = conn.execute(
            """SELECT status, error, song_id, offset_in_song_s, concert_offset_s,
                      sync_method, sync_confidence, meta
                 FROM media WHERE id = %s""",
            (media_id,),
        ).fetchone()
    return {
        "id": media_id,
        "status": row[0],
        "error": row[1],
        "song_id": str(row[2]) if row[2] else None,
        "offset_in_song_s": float(row[3]) if row[3] is not None else None,
        "concert_offset_s": float(row[4]) if row[4] is not None else None,
        "sync_method": row[5],
        "sync_confidence": float(row[6]) if row[6] is not None else None,
        "meta": row[7],
    }


def test_tc_tmi_13_clips_sync_within_quarter_second(db_url, concert_env):
    mc = concert_env["mc"]
    concert = concert_env["concert"]
    tmp = concert_env["tmp"]

    # live-1 starts at 0.0 s (duration 70 s), live-2 starts at 130.0 s (70 + 60 s order gap)
    cases = [
        ("c1.mov", concert_env["song1_y"], concert_env["live1"], 12.40, 15.0, 0.0, "2027-02-27T21:00:13+02:00"),
        ("c2.mov", concert_env["song1_y"], concert_env["live1"], 38.75, 14.0, 0.0, None),
        ("c3.mov", concert_env["song2_y"], concert_env["live2"], 21.30, 15.0, 130.0, "2027-02-27T21:02:32+02:00"),
    ]
    for name, song_y, expected_song, offset_s, dur_s, song_start_t, cdate in cases:
        clip_y = make_clip(song_y, offset_s, dur_s, seed=7, crowd_snr_db=6.0)
        video_bytes = _mux_video_with_audio(tmp / name, clip_y, duration_s=dur_s, creationdate=cdate)
        res = _upload_and_ingest(db_url, mc, concert_id=concert, data=video_bytes, ext=".mov", filename=name)

        assert res["status"] == "placed", res
        assert res["error"] is None
        assert res["song_id"] == expected_song
        assert res["sync_method"] == "audio_song"
        assert res["sync_confidence"] is not None and res["sync_confidence"] >= 0.6
        assert abs(res["offset_in_song_s"] - offset_s) <= 0.25
        assert res["concert_offset_s"] == pytest.approx(song_start_t + res["offset_in_song_s"], abs=0.01)

    with psycopg.connect(db_url) as conn:
        queued = conn.execute(
            "SELECT count(*) FROM jobs WHERE concert_id = %s AND kind = 'recompute_reactions' AND status = 'queued'",
            (concert,),
        ).fetchone()[0]
    assert queued == 1


def test_tc_tmi_14_unrelated_audio_clip_is_unplaced(db_url, concert_env):
    unrelated_y = make_clip(make_song(seed=99, duration_s=60.0), 10.0, 15.0, seed=5)
    video_bytes = _mux_video_with_audio(
        concert_env["tmp"] / "radu_other.mp4", unrelated_y, duration_s=15.0,
    )
    res = _upload_and_ingest(
        db_url, concert_env["mc"], concert_id=concert_env["concert"],
        data=video_bytes, ext=".mp4", filename="radu_strada.mp4",
    )
    assert res["status"] == "unplaced"
    assert res["error"] == "sync_low_confidence"
    assert res["sync_confidence"] is not None and res["sync_confidence"] < 0.3
    assert res["song_id"] is None


def test_tc_tmi_16_soundless_clip_placed_by_exif_with_low_confidence(db_url, concert_env):
    # Ioana's clip filmed with sound muted during live-1 (21:00:35 -> concert_t = 35 s)
    silent_bytes = _mux_video_with_audio(
        concert_env["tmp"] / "ioana_muted.mov", None,
        duration_s=4.0, silent_track=True, creationdate="2027-02-27T21:00:35+02:00",
    )
    res = _upload_and_ingest(
        db_url, concert_env["mc"], concert_id=concert_env["concert"],
        data=silent_bytes, ext=".mov", filename="ioana_fara_sunet.mov",
    )
    assert res["status"] == "placed"
    assert res["sync_method"] == "exif"
    assert res["sync_confidence"] == pytest.approx(0.4)
    assert res["song_id"] == concert_env["live1"]
    assert res["offset_in_song_s"] == pytest.approx(35.0)
    assert res["concert_offset_s"] == pytest.approx(35.0)
    assert res["meta"]["has_audio"] is False

    # Soundless clip without capture timestamp -> unplaced / no_audio
    no_ts_bytes = _mux_video_with_audio(
        concert_env["tmp"] / "no_audio_no_ts.mov", None, duration_s=3.0, silent_track=False,
    )
    res2 = _upload_and_ingest(
        db_url, concert_env["mc"], concert_id=concert_env["concert"],
        data=no_ts_bytes, ext=".mov", filename="no_audio.mov",
    )
    assert res2["status"] == "unplaced"
    assert res2["error"] == "no_audio"


def test_tc_tmi_18_photos_with_capture_time_placed_on_songs(db_url, concert_env):
    mc = concert_env["mc"]
    concert = concert_env["concert"]

    # 1. Photo during live-1 (21:00:45 -> concert_t = 45 s)
    p1 = _upload_and_ingest(
        db_url, mc, concert_id=concert,
        data=_make_jpeg(dt_original="2027:02:27 21:00:45"), ext=".jpg", filename="ana_1.jpg",
    )
    assert (p1["status"], p1["sync_method"], p1["song_id"]) == ("placed", "exif", concert_env["live1"])
    assert p1["sync_confidence"] == pytest.approx(0.7)
    assert (p1["offset_in_song_s"], p1["concert_offset_s"]) == (45.0, 45.0)

    # 2. Photo during live-2 (starts at 130 s; 21:02:35 -> concert_t = 155 s -> offset 25 s)
    p2 = _upload_and_ingest(
        db_url, mc, concert_id=concert,
        data=_make_jpeg(dt_original="2027:02:27 21:02:35"), ext=".jpg", filename="ana_2.jpg",
    )
    assert (p2["status"], p2["sync_method"], p2["song_id"]) == ("placed", "exif", concert_env["live2"])
    assert p2["sync_confidence"] == pytest.approx(0.7)
    assert (p2["offset_in_song_s"], p2["concert_offset_s"]) == (25.0, 155.0)

    # 3. Photo outside concert (before stage start) -> unplaced / outside_concert
    p_out = _upload_and_ingest(
        db_url, mc, concert_id=concert,
        data=_make_jpeg(dt_original="2027:02:27 20:40:00"), ext=".jpg", filename="before.jpg",
    )
    assert (p_out["status"], p_out["error"]) == ("unplaced", "outside_concert")

    # 4. Mihai's WhatsApp photo (no EXIF DateTimeOriginal) -> unplaced, no error (P0)
    p_wa = _upload_and_ingest(
        db_url, mc, concert_id=concert,
        data=_make_jpeg(dt_original=None), ext=".jpg", filename="mihai_whatsapp.jpg",
    )
    assert (p_wa["status"], p_wa["error"]) == ("unplaced", None)

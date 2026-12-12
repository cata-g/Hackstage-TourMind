"""TC-TMI-08, TC-TMI-10, TC-TMI-11 · TMI-05, TMI-06 (I, P0): ingest_media pre-processing end-to-end."""
from __future__ import annotations

import hashlib
import io
import json
import shutil
import subprocess
import uuid
from datetime import datetime, timezone
from fractions import Fraction
from pathlib import Path

import httpx
import pillow_heif
import psycopg
import pytest
import soundfile as sf
from PIL import Image
from tourmind_common import jobs, keys
from tourmind_common.storage import client_from_env

from tests.support.api import api_url  # noqa: F401  (fixture)
from tests.support.db import db_url, make_concert  # noqa: F401  (fixture)
from worker.handlers.media import ingest_media

pillow_heif.register_heif_opener()

pytestmark = pytest.mark.integration


@pytest.fixture
def mc(db_url, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", db_url)
    client = client_from_env()
    for bucket in ("raw", "derived"):
        if not client.bucket_exists(bucket):
            client.make_bucket(bucket)
    return client


def _insert_media(conn: psycopg.Connection, mc, *, concert_id: str, data: bytes,
                  ext: str, filename: str, mime: str = "application/octet-stream",
                  source: str = "fan") -> tuple[str, str, str]:
    media_id = str(uuid.uuid4())
    storage_key = keys.media_raw_key(concert_id, media_id, ext)
    digest = hashlib.sha256(data).hexdigest()
    mc.put_object("raw", storage_key, io.BytesIO(data), length=len(data), content_type=mime)
    conn.execute(
        """INSERT INTO media (id, concert_id, source, type, storage_key, sha256, mime, size_bytes,
                              original_filename, status, consent_promo)
           VALUES (%s, %s, %s, 'video', %s, %s, %s, %s, %s, 'uploaded', true)""",
        (media_id, concert_id, source, storage_key, "pending", mime, len(data), filename),
    )
    return media_id, storage_key, digest


def _get_bytes(mc, bucket: str, key: str) -> bytes:
    resp = mc.get_object(bucket, key)
    try:
        return resp.read()
    finally:
        resp.close()
        resp.release_conn()


def _ffprobe(path: Path) -> dict:
    ffprobe = shutil.which("ffprobe")
    assert ffprobe
    proc = subprocess.run(
        [ffprobe, "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path)],
        capture_output=True, text=True, check=True,
    )
    return json.loads(proc.stdout)


def _make_hevc_mov(path: Path, *, duration_s: float = 2.4) -> bytes:
    ffmpeg = shutil.which("ffmpeg")
    assert ffmpeg
    subprocess.run(
        [
            ffmpeg, "-v", "error", "-y",
            "-f", "lavfi", "-i", f"testsrc=size=640x360:rate=30:duration={duration_s}",
            "-f", "lavfi", "-i", f"sine=frequency=523:sample_rate=48000:duration={duration_s}",
            "-c:v", "libx265", "-preset", "ultrafast", "-pix_fmt", "yuv420p10le", "-tag:v", "hvc1",
            "-c:a", "aac",
            "-metadata", "com.apple.quicktime.make=Apple",
            "-metadata", "com.apple.quicktime.model=iPhone 15",
            "-metadata", "com.apple.quicktime.creationdate=2027-02-27T21:10:00+0200",
            str(path),
        ],
        check=True,
    )
    return path.read_bytes()


def _make_photo_bytes(*, fmt: str, size: tuple[int, int] = (800, 600),
                      with_gps: bool = False, orientation: int = 1,
                      with_offset: bool = True) -> bytes:
    img = Image.new("RGB", size, (180, 70, 120))
    exif = Image.Exif()
    exif[0x010F] = "Apple"
    exif[0x0110] = "iPhone 15 Pro"
    exif[0x0112] = orientation
    exif_ifd = {0x9003: "2027:02:27 21:15:30", 0x9291: "250"}
    if with_offset:
        exif_ifd[0x9011] = "+02:00"
    exif[0x8769] = exif_ifd
    if with_gps:
        exif[0x8825] = {
            1: "N",
            2: (46.0, 46.0, 16.32),
            3: "E",
            4: (23.0, 37.0, 24.96),
            6: 345.0,
        }
    buf = io.BytesIO()
    img.save(buf, format=fmt, exif=exif.tobytes())
    return buf.getvalue()


def test_tc_tmi_08_hevc_and_heic_processing(db_url, mc, tmp_path: Path):
    mov_bytes = _make_hevc_mov(tmp_path / "ana_clip.mov", duration_s=2.2)
    heic_bytes = _make_photo_bytes(fmt="HEIF", size=(800, 500), orientation=6)

    with psycopg.connect(db_url, autocommit=True) as conn:
        concert = make_concert(conn)
        mov_id, mov_raw_key, mov_sha = _insert_media(
            conn, mc, concert_id=concert, data=mov_bytes, ext=".mov", filename="IMG_4521.MOV",
        )
        heic_id, heic_raw_key, heic_sha = _insert_media(
            conn, mc, concert_id=concert, data=heic_bytes, ext=".heic", filename="IMG_4530.HEIC",
        )
        j1 = jobs.enqueue(conn, "ingest_media", {"media_id": mov_id}, concert_id=concert)
        j2 = jobs.enqueue(conn, "ingest_media", {"media_id": heic_id}, concert_id=concert)

        assert jobs.run_once(conn, {"ingest_media": ingest_media})
        assert jobs.run_once(conn, {"ingest_media": ingest_media})
        assert conn.execute("SELECT status FROM jobs WHERE id = %s", (j1,)).fetchone()[0] == "done"
        assert conn.execute("SELECT status FROM jobs WHERE id = %s", (j2,)).fetchone()[0] == "done"

        mov_row = conn.execute(
            "SELECT type, mime, sha256, proxy_key, audio_key, thumbs_prefix, status FROM media WHERE id = %s",
            (mov_id,),
        ).fetchone()
        heic_row = conn.execute(
            "SELECT type, mime, sha256, proxy_key, thumbs_prefix, width, height, rotation, status"
            " FROM media WHERE id = %s",
            (heic_id,),
        ).fetchone()

    # 1. HEVC .mov -> H.264 8-bit yuv420p proxy playable in Chrome
    assert mov_row[0] == "video" and mov_row[1] == "video/quicktime" and mov_row[2] == mov_sha
    assert mov_row[6] in ("placed", "unplaced")
    proxy_local = tmp_path / "proxy_out.mp4"
    mc.fget_object("derived", mov_row[3], str(proxy_local))
    p_info = _ffprobe(proxy_local)
    v_stream = next(s for s in p_info["streams"] if s["codec_type"] == "video")
    assert v_stream["codec_name"] == "h264"
    assert v_stream["pix_fmt"] == "yuv420p"

    # 2. HEIC photo -> JPEG copy in derived (`proxy_key` = photo.jpg) + orientation transposed (800x500 rot 90 -> 500x800)
    assert heic_row[0] == "photo" and heic_row[1] == "image/heic" and heic_row[2] == heic_sha
    assert heic_row[3] == keys.media_derived_key(concert, heic_id, "photo.jpg")
    assert (heic_row[5], heic_row[6], heic_row[7]) == (500, 800, 90)
    jpg_bytes = _get_bytes(mc, "derived", heic_row[3])
    with Image.open(io.BytesIO(jpg_bytes)) as jpg_img:
        assert jpg_img.format == "JPEG"
        assert jpg_img.size == (500, 800)

    # 3. Originals in `raw` remain byte-for-byte untouched (identical sha256)
    assert hashlib.sha256(_get_bytes(mc, "raw", mov_raw_key)).hexdigest() == mov_sha
    assert hashlib.sha256(_get_bytes(mc, "raw", heic_raw_key)).hexdigest() == heic_sha


def test_tc_tmi_10_photo_exif_strips_gps(db_url, mc):
    gps_jpg = _make_photo_bytes(fmt="JPEG", with_gps=True, with_offset=True)
    # Sanity-check that the input bytes genuinely carry GPS EXIF data before ingest
    with Image.open(io.BytesIO(gps_jpg)) as src_img:
        assert dict(src_img.getexif().get_ifd(0x8825)), "fixture must contain GPSInfo IFD"

    with psycopg.connect(db_url, autocommit=True) as conn:
        concert = make_concert(conn)
        media_id, _, _ = _insert_media(
            conn, mc, concert_id=concert, data=gps_jpg, ext=".jpg", filename="ana_gps.jpg",
        )
        jobs.enqueue(conn, "ingest_media", {"media_id": media_id}, concert_id=concert)
        assert jobs.run_once(conn, {"ingest_media": ingest_media})

        captured_at, cap_src, device_model, meta, thumbs_prefix = conn.execute(
            "SELECT captured_at, captured_at_source, device_model, meta, thumbs_prefix FROM media WHERE id = %s",
            (media_id,),
        ).fetchone()

    assert captured_at == datetime(2027, 2, 27, 19, 15, 30, 250000, tzinfo=timezone.utc)
    assert cap_src == "exif"
    assert device_model == "Apple iPhone 15 Pro"

    meta_blob = json.dumps(meta).lower()
    for forbidden in ("gps", "lat", "lon", "altitude", "46.0", "23.0", "16.32", "24.96", "34853"):
        assert forbidden not in meta_blob, f"forbidden GPS token {forbidden!r} leaked into media.meta: {meta}"

    # Derived thumbnail also has zero GPS EXIF
    thumb_bytes = _get_bytes(mc, "derived", f"{thumbs_prefix}0.jpg")
    with Image.open(io.BytesIO(thumb_bytes)) as thumb_img:
        assert not dict(thumb_img.getexif().get_ifd(0x8825))


def test_tc_tmi_11_video_proxy_audio_and_thumbs(db_url, api_url, mc, tmp_path: Path):
    # 4.4 s clip -> 3 windows of 2 s ([0,2], [2,4], [4,4.4]); 2560x1440 rotated 90 deg at 24 fps, 48 kHz stereo + GPS tag
    ffmpeg = shutil.which("ffmpeg")
    assert ffmpeg
    unrotated_path = tmp_path / "ana_oversized_raw.mov"
    clip_path = tmp_path / "ana_oversized.mov"
    subprocess.run(
        [
            ffmpeg, "-v", "error", "-y",
            "-f", "lavfi", "-i", "testsrc=size=2560x1440:rate=24:duration=4.4",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=4.4",
            "-af", "pan=stereo|c0=c0|c1=c0",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            "-c:a", "aac",
            str(unrotated_path),
        ],
        check=True,
    )
    subprocess.run(
        [
            ffmpeg, "-v", "error", "-y",
            "-display_rotation:v:0", "-90",
            "-i", str(unrotated_path),
            "-c", "copy",
            "-movflags", "+use_metadata_tags",
            "-metadata", "com.apple.quicktime.location.ISO6709=+46.7712+023.6236+345.000/",
            "-metadata", "com.apple.quicktime.creationdate=2027-02-27T21:20:00+02:00",
            str(clip_path),
        ],
        check=True,
    )

    with psycopg.connect(db_url, autocommit=True) as conn:
        concert = make_concert(conn)
        media_id, _, _ = _insert_media(
            conn, mc, concert_id=concert, data=clip_path.read_bytes(), ext=".mov", filename="ana_4k.mov",
        )

    # Stream SSE while running ingest_media to confirm media status updates are published
    sse_media_events: list[dict] = []
    with httpx.Client(timeout=15) as client, \
            client.stream("GET", f"{api_url}/api/events", params={"concert_id": concert}) as sse:
        lines = sse.iter_lines()
        assert next(lines) == ": connected"

        with psycopg.connect(db_url, autocommit=True) as conn:
            jobs.enqueue(conn, "ingest_media", {"media_id": media_id}, concert_id=concert)
            assert jobs.run_once(conn, {"ingest_media": ingest_media})

        for line in lines:
            if line.startswith("data:"):
                ev = json.loads(line[len("data:"):])
                if ev.get("type") == "media" and ev.get("id") == media_id:
                    sse_media_events.append(ev)
                if ev.get("type") == "job" and ev.get("status") == "done":
                    break

    assert len(sse_media_events) >= 2
    assert sse_media_events[0]["status"] == "processing"
    assert sse_media_events[-1]["status"] in ("placed", "unplaced")

    with psycopg.connect(db_url) as conn:
        proxy_key, audio_key, thumbs_prefix, width, height, rotation, meta = conn.execute(
            "SELECT proxy_key, audio_key, thumbs_prefix, width, height, rotation, meta FROM media WHERE id = %s",
            (media_id,),
        ).fetchone()

    assert (width, height, rotation) == (1440, 2560, 90)
    assert "46.7712" not in json.dumps(meta) and "location" not in json.dumps(meta).lower()

    # 1. Proxy: H.264, long side <= 1920, upright (1080x1920), constant 30 fps, rotation applied & cleared, no GPS
    proxy_file = tmp_path / "proxy.mp4"
    mc.fget_object("derived", proxy_key, str(proxy_file))
    p_info = _ffprobe(proxy_file)
    v_stream = next(s for s in p_info["streams"] if s["codec_type"] == "video")
    assert v_stream["codec_name"] == "h264"
    pw, ph = int(v_stream["width"]), int(v_stream["height"])
    assert max(pw, ph) <= 1920 and pw < ph  # upright portrait (1080x1920)
    assert float(Fraction(v_stream["r_frame_rate"])) == 30.0
    assert float(Fraction(v_stream["avg_frame_rate"])) == pytest.approx(30.0, abs=0.2)
    assert "rotate" not in {k.lower() for k in (v_stream.get("tags") or {})}
    assert "46.7712" not in json.dumps(p_info)

    # 2. Audio: WAV mono 22,050 Hz
    wav_file = tmp_path / "audio.wav"
    mc.fget_object("derived", audio_key, str(wav_file))
    wav_info = sf.info(str(wav_file))
    assert wav_info.channels == 1
    assert wav_info.samplerate == 22050
    assert wav_info.duration == pytest.approx(4.4, abs=0.2)

    # 3. Preview thumbnails: one per 2 s window (3 windows for 4.4 s)
    assert thumbs_prefix == keys.media_thumbs_prefix(concert, media_id)
    for idx in range(3):
        t_bytes = _get_bytes(mc, "derived", keys.media_thumb_key(concert, media_id, idx))
        with Image.open(io.BytesIO(t_bytes)) as t_img:
            assert t_img.format == "JPEG"
            assert max(t_img.size) <= 640
            assert t_img.width < t_img.height  # upright portrait


def test_validation_errors_fail_media_without_job_retry(db_url, mc):
    with psycopg.connect(db_url, autocommit=True) as conn:
        concert = make_concert(conn)
        pdf_id, _, _ = _insert_media(
            conn, mc, concert_id=concert,
            data=b"%PDF-1.7\nnot a video", ext=".mp4", filename="clip.mp4",
        )
        trunc_id, _, _ = _insert_media(
            conn, mc, concert_id=concert,
            data=b"\x00\x00\x00\x14ftypqt  \x20\x05\x03\x00qt  \x00\x00\x02\x00mdat\xde\xad",
            ext=".mov", filename="broken.mov",
        )
        j_pdf = jobs.enqueue(conn, "ingest_media", {"media_id": pdf_id}, concert_id=concert)
        j_trunc = jobs.enqueue(conn, "ingest_media", {"media_id": trunc_id}, concert_id=concert)

        assert jobs.run_once(conn, {"ingest_media": ingest_media})
        assert jobs.run_once(conn, {"ingest_media": ingest_media})
        # Queue is now empty: neither validation failure was re-queued for a second attempt
        assert not jobs.run_once(conn, {"ingest_media": ingest_media})

        assert conn.execute("SELECT status, error FROM media WHERE id = %s", (pdf_id,)).fetchone() == (
            "failed", "unsupported_format",
        )
        assert conn.execute("SELECT status, error FROM media WHERE id = %s", (trunc_id,)).fetchone() == (
            "failed", "corrupt_file",
        )
        assert conn.execute("SELECT status, attempts FROM jobs WHERE id = %s", (j_pdf,)).fetchone() == ("done", 1)
        assert conn.execute("SELECT status, attempts FROM jobs WHERE id = %s", (j_trunc,)).fetchone() == ("done", 1)

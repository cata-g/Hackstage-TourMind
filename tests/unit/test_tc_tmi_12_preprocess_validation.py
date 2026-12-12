"""TC-TMI-12 · TMI-06 (U, P0): content-based format & corruption validation, duration limit, timestamp parsing."""
from __future__ import annotations

import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import pytest
from PIL import Image

from worker.memory.preprocess import (
    MediaValidationError,
    iter_windows,
    parse_exif_datetime,
    parse_quicktime_datetime,
    preprocess_file,
)


def _make_mov(path: Path, *, duration_s: float = 2.0, faststart: bool = False) -> None:
    ffmpeg = shutil.which("ffmpeg")
    assert ffmpeg, "ffmpeg is required for video tests"
    cmd = [
        ffmpeg, "-v", "error", "-y",
        "-f", "lavfi", "-i", f"testsrc=size=320x240:rate=24:duration={duration_s}",
        "-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=44100:duration={duration_s}",
        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
        "-c:a", "aac",
    ]
    if faststart:
        cmd += ["-movflags", "+faststart"]
    cmd.append(str(path))
    subprocess.run(cmd, check=True)


def test_tc_tmi_12_pdf_renamed_mp4_and_truncated_mov(tmp_path: Path):
    # 1. A PDF file renamed clip.mp4 -> unsupported_format (checked by content, not extension)
    fake_mp4 = tmp_path / "clip.mp4"
    fake_mp4.write_bytes(b"%PDF-1.7\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n")
    with pytest.raises(MediaValidationError) as exc_pdf:
        preprocess_file(fake_mp4, tmp_path / "out_pdf")
    assert exc_pdf.value.code == "unsupported_format"

    # 2. A valid .mov truncated so moov/tail is missing -> corrupt_file
    full_mov = tmp_path / "valid.mov"
    _make_mov(full_mov, duration_s=2.0, faststart=False)
    raw_bytes = full_mov.read_bytes()
    trunc_mov = tmp_path / "truncated.mov"
    trunc_mov.write_bytes(raw_bytes[: max(64, len(raw_bytes) // 3)])
    with pytest.raises(MediaValidationError) as exc_mov:
        preprocess_file(trunc_mov, tmp_path / "out_mov")
    assert exc_mov.value.code == "corrupt_file"

    # 3. A faststart .mov (moov at start) truncated mid-mdat -> corrupt_file
    fast_mov = tmp_path / "fast.mov"
    _make_mov(fast_mov, duration_s=3.0, faststart=True)
    fast_bytes = fast_mov.read_bytes()
    trunc_fast = tmp_path / "truncated_fast.mov"
    trunc_fast.write_bytes(fast_bytes[: len(fast_bytes) // 3])
    with pytest.raises(MediaValidationError) as exc_fast:
        preprocess_file(trunc_fast, tmp_path / "out_fast")
    assert exc_fast.value.code == "corrupt_file"


def test_corrupt_photo_and_empty_file_and_unsupported_codecs(tmp_path: Path):
    empty = tmp_path / "empty.mov"
    empty.write_bytes(b"")
    with pytest.raises(MediaValidationError) as exc_empty:
        preprocess_file(empty, tmp_path / "out_empty")
    assert exc_empty.value.code == "corrupt_file"

    # Truncated JPEG header -> corrupt_file
    bad_jpg = tmp_path / "broken.jpg"
    bad_jpg.write_bytes(b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01")
    with pytest.raises(MediaValidationError) as exc_jpg:
        preprocess_file(bad_jpg, tmp_path / "out_jpg")
    assert exc_jpg.value.code == "corrupt_file"

    # GIF renamed .jpg -> unsupported_format
    gif_as_jpg = tmp_path / "anim.jpg"
    img = Image.new("RGB", (32, 32), (10, 20, 30))
    img.save(gif_as_jpg, format="GIF")
    with pytest.raises(MediaValidationError) as exc_gif:
        preprocess_file(gif_as_jpg, tmp_path / "out_gif")
    assert exc_gif.value.code == "unsupported_format"


def test_fan_duration_limit_vs_pro_unlimited(tmp_path: Path, monkeypatch):
    import worker.memory.preprocess as pp

    clip = tmp_path / "clip.mp4"
    _make_mov(clip, duration_s=1.5)
    monkeypatch.setattr(pp, "FAN_MAX_DURATION_S", 1.0)

    with pytest.raises(MediaValidationError) as exc_fan:
        preprocess_file(clip, tmp_path / "out_fan", source="fan")
    assert exc_fan.value.code == "too_long"

    res_pro = preprocess_file(clip, tmp_path / "out_pro", source="pro")
    assert res_pro.media_type == "video"
    assert res_pro.duration_s and res_pro.duration_s > 1.0


def test_timestamp_parsing_and_window_midpoints():
    # EXIF with explicit offset (+02:00) + subseconds
    dt1 = parse_exif_datetime("2027:02:27 21:15:30", "+02:00", "250", "Europe/Bucharest")
    assert dt1 == datetime(2027, 2, 27, 19, 15, 30, 250000, tzinfo=timezone.utc)

    # EXIF without offset -> falls back to concerts.timezone
    dt2 = parse_exif_datetime("2027:07:10 21:00:00", None, None, "Europe/Bucharest")
    assert dt2 == datetime(2027, 7, 10, 18, 0, 0, tzinfo=timezone.utc)  # EEST is UTC+3

    # QuickTime creationdate (+0200 without colon) and zero-epoch suppression
    qt = parse_quicktime_datetime("2027-02-27T21:05:10+0200", "Europe/Bucharest")
    assert qt == datetime(2027, 2, 27, 19, 5, 10, tzinfo=timezone.utc)
    assert parse_quicktime_datetime("1970-01-01T00:00:00.000000Z", "Europe/Bucharest") is None

    assert iter_windows(4.4) == [(0, 0.0, 2.0), (1, 2.0, 4.0), (2, 4.0, 4.4)]

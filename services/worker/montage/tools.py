"""FFmpeg / ffprobe helpers shared by the montage steps."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path


def bin_path(name: str) -> str:
    """ffmpeg / ffprobe from FFMPEG_DIR, else from PATH."""
    override = os.environ.get("FFMPEG_DIR")
    if override:
        candidate = Path(override) / (f"{name}.exe" if os.name == "nt" else name)
        if candidate.is_file():
            return str(candidate)
    found = shutil.which(name)
    if not found:
        raise RuntimeError(f"{name} binary not found in PATH")
    return found


def run(cmd: list[str], *, check: bool = True) -> subprocess.CompletedProcess:
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check and proc.returncode != 0:
        raise RuntimeError(f"{Path(cmd[0]).name} failed ({proc.returncode}): {proc.stderr.strip()[-800:]}")
    return proc


def ffmpeg(*args: str) -> subprocess.CompletedProcess:
    return run([bin_path("ffmpeg"), "-hide_banner", "-nostdin", "-y", *args])


def probe(path: str | Path) -> dict:
    """ffprobe JSON (format + streams)."""
    out = run([bin_path("ffprobe"), "-v", "error", "-print_format", "json", "-show_format", "-show_streams",
               str(path)])
    return json.loads(out.stdout)


def display_size(path: str | Path) -> tuple[int, int]:
    """Width and height of the first video stream as displayed (rotation applied)."""
    stream = next(s for s in probe(path)["streams"] if s["codec_type"] == "video")
    w, h = int(stream["width"]), int(stream["height"])
    rotation = 0
    for side in stream.get("side_data_list", []):
        if "rotation" in side:
            rotation = int(round(float(side["rotation"])))
    rotation = rotation or int(stream.get("tags", {}).get("rotate", 0) or 0)
    return (h, w) if abs(rotation) % 180 == 90 else (w, h)

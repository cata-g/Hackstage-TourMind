"""Video pieces cut from the ORIGINALS, not from the proxies (11 §10.1, TMM-09).

Each video shot of an EDL becomes one H.264 piece (CRF 18, veryfast, 30 fps, no audio) in the target format:
  * 9:16 (or any target) from a source of the same orientation or from landscape: centred crop;
  * 16:9 from a vertical source: the picture in the middle over the same picture enlarged and blurred.
The piece starts one frame before `src_in_s` and is trimmed back, so the first frame is never lost to seek rounding,
and it has exactly round(duration * fps) frames.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from tourmind_common import keys

from worker.montage.tools import ffmpeg, display_size, probe

FPS = 30
BLUR = "boxblur=40:8"


@dataclass(frozen=True)
class MediaSource:
    """Where the original of a media lives (`media.storage_key` in the `raw` bucket)."""
    storage_key: str
    bucket: str = "raw"


def frame_count(duration_s: float, fps: int = FPS) -> int:
    return max(1, round(duration_s * fps))


def blurred_background(src_w: int, src_h: int, width: int, height: int) -> bool:
    """True for a landscape target filled from a portrait source (11 §10.1)."""
    return width > height and src_h > src_w


def geometry_filter(src_w: int, src_h: int, width: int, height: int) -> str:
    if blurred_background(src_w, src_h, width, height):
        return (f"split[a][b];[a]scale={width}:{height}:force_original_aspect_ratio=increase,"
                f"crop={width}:{height},{BLUR}[bg];[b]scale={width}:{height}:force_original_aspect_ratio=decrease[fg];"
                f"[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1")
    return f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},setsar=1"


def cut_shot(src: str | Path, dst: str | Path, *, src_in_s: float, duration_s: float, width: int, height: int,
             fps: int = FPS) -> Path:
    """One piece, exactly `frame_count(duration_s)` frames long."""
    n = frame_count(duration_s, fps)
    margin = 1.0 / fps
    seek = max(0.0, src_in_s - margin)
    lead = src_in_s - seek
    src_w, src_h = display_size(src)  # rotation is applied by ffmpeg's autorotate, so the display size is what we crop
    graph = (f"[0:v]fps={fps},trim=start={lead:.6f},setpts=PTS-STARTPTS,"
             f"{geometry_filter(src_w, src_h, width, height)}[v]")
    ffmpeg("-ss", f"{seek:.6f}", "-i", str(src), "-t", f"{lead + duration_s + 2 * margin:.6f}",
           "-filter_complex", graph, "-map", "[v]", "-frames:v", str(n), "-an", "-r", str(fps),
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
           "-movflags", "+faststart", "-map_metadata", "-1", str(dst))
    got = int(next(s for s in probe(dst)["streams"] if s["codec_type"] == "video").get("nb_frames", n))
    if got != n:
        raise RuntimeError(f"piece has {got} frames, expected {n} (the source is too short for this shot)")
    return Path(dst)


def precut_edl(mc, edl: dict, *, edl_id: str, media: dict[str, MediaSource], work_dir: str | Path) -> dict[int, str]:
    """Cuts every video shot of the EDL and uploads the pieces to `renders`; returns {shot index: object key}."""
    work = Path(work_dir)
    work.mkdir(parents=True, exist_ok=True)
    width, height, fps = edl["target"]["width"], edl["target"]["height"], edl["target"].get("fps", FPS)
    originals: dict[str, Path] = {}
    out: dict[int, str] = {}
    for i, shot in enumerate(edl["shots"]):
        if shot["kind"] != "video":
            continue
        media_id = shot["media_id"]
        if media_id not in originals:
            source = media[media_id]
            local = work / f"orig_{media_id}{Path(source.storage_key).suffix or '.bin'}"
            mc.fget_object(source.bucket, source.storage_key, str(local))
            originals[media_id] = local
        piece = cut_shot(originals[media_id], work / f"cut_{i}.mp4", src_in_s=float(shot["src_in_s"]),
                         duration_s=float(shot["duration_s"]), width=width, height=height, fps=fps)
        key = keys.cut_key(edl["concert_id"], edl_id, i)
        mc.fput_object("renders", key, str(piece), content_type="video/mp4")
        out[i] = key
    return out


def delete_cuts(mc, cut_keys: dict[int, str]) -> None:
    """The intermediate pieces are removed once the render is stored (11 §10.8)."""
    for key in cut_keys.values():
        mc.remove_object("renders", key)

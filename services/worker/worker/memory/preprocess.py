"""Media pre-processing (10 §7, §11; TMI-05, TMI-06): content verification, GPS-free metadata, derived files.

Pure filesystem operations (no DB or MinIO): takes a local file + temp workdir and produces verified metadata,
H.264 30 fps proxy (`proxy.mp4`), 22.05 kHz mono WAV (`audio.wav`), 2 s midpoint thumbnails (`thumbs/{n}.jpg`),
and a full-resolution JPEG copy (`photo.jpg`) for HEIC photos.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from datetime import datetime, timezone
from fractions import Fraction
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo

import pillow_heif
from PIL import Image, ImageOps

pillow_heif.register_heif_opener()

WINDOW_S = 2.0
FAN_MAX_DURATION_S = 300.0  # 10 §6: 5 minutes max per fan clip; pro/team have no duration cap
PROXY_MAX_SIDE = 1920
PROXY_FPS = 30
THUMB_MAX_SIDE = 640
AUDIO_SR = 22050

# Explicit EXIF tag IDs (10 §7 step 2). 0x8825 (GPSInfo) is intentionally never read.
_TAG_MAKE = 0x010F
_TAG_MODEL = 0x0110
_TAG_ORIENTATION = 0x0112
_EXIF_IFD = 0x8769
_TAG_DATETIME_ORIGINAL = 0x9003
_TAG_OFFSET_TIME_ORIGINAL = 0x9011
_TAG_SUBSEC_TIME_ORIGINAL = 0x9291

_ORIENTATION_ROTATION = {1: 0, 2: 0, 3: 180, 4: 180, 5: 90, 6: 90, 7: 270, 8: 270}

_QT_BOXES = {b"ftyp", b"moov", b"mdat", b"wide", b"free", b"skip", b"pnot"}
_HEIC_BRANDS = {b"heic", b"heix", b"heim", b"heis"}
_AVIF_BRANDS = {b"avif", b"avis"}
_AUDIO_ONLY_BRANDS = {b"M4A ", b"M4B ", b"F4A "}
_SUPPORTED_VIDEO_CODECS = {"h264", "hevc"}
_PHOTO_MIMES = {"JPEG": "image/jpeg", "PNG": "image/png", "HEIF": "image/heic"}

_ISO_OFFSET_NO_COLON = re.compile(r"([+-]\d{2})(\d{2})$")

ErrorCode = Literal["unsupported_format", "corrupt_file", "too_long"]


class MediaValidationError(Exception):
    """Deterministic validation failure (10 §11): sets media.status = 'failed' without retrying the job."""

    def __init__(self, code: ErrorCode, detail: str = "") -> None:
        self.code: ErrorCode = code
        self.detail = detail
        super().__init__(f"{code}: {detail}" if detail else code)


@dataclass(frozen=True)
class PreprocessResult:
    media_type: Literal["video", "photo"]
    mime: str
    captured_at: datetime | None
    captured_at_source: Literal["exif", "quicktime"] | None
    device_model: str | None
    duration_s: float | None
    width: int
    height: int
    fps: float | None
    rotation: int
    meta: dict
    proxy_path: Path | None = None      # proxy.mp4 for video, photo.jpg for HEIC
    proxy_derived_name: str | None = None
    audio_path: Path | None = None      # audio.wav when video has an audio stream
    thumb_paths: list[Path] = field(default_factory=list)


def _bin(name: str) -> str:
    override_dir = os.environ.get("FFMPEG_DIR")
    if override_dir:
        candidate = Path(override_dir) / (f"{name}.exe" if os.name == "nt" else name)
        if candidate.is_file():
            return str(candidate)
    found = shutil.which(name)
    if not found:
        raise RuntimeError(f"{name} binary not found in PATH")
    return found


def iter_windows(duration_s: float, window_s: float = WINDOW_S) -> list[tuple[int, float, float]]:
    """2 s windows [t0, t1] across `duration_s` (10 §7 step 6, §9)."""
    if duration_s <= 0:
        return [(0, 0.0, 0.0)]
    out: list[tuple[int, float, float]] = []
    idx = 0
    while idx * window_s < duration_s - 1e-3:
        t0 = round(idx * window_s, 3)
        t1 = round(min((idx + 1) * window_s, duration_s), 3)
        out.append((idx, t0, t1))
        idx += 1
    return out or [(0, 0.0, round(duration_s, 3))]


def _clean_str(val: object) -> str | None:
    if val is None:
        return None
    if isinstance(val, bytes):
        val = val.decode("utf-8", errors="replace")
    s = str(val).replace("\x00", " ").strip()
    return s or None


def _combine_device(make: str | None, model: str | None) -> str | None:
    if make and model:
        if model.lower().startswith(make.lower()):
            return model
        return f"{make} {model}"
    return model or make


def parse_exif_datetime(dt_raw: str | None, offset_raw: str | None, subsec_raw: str | None,
                        concert_tz: str) -> datetime | None:
    """Parses EXIF DateTimeOriginal ('YYYY:MM:DD HH:MM:SS') into UTC using OffsetTimeOriginal or concert_tz."""
    dt_str = _clean_str(dt_raw)
    if not dt_str or dt_str.startswith("0000:00:00"):
        return None
    try:
        naive = datetime.strptime(dt_str, "%Y:%m:%d %H:%M:%S")
    except ValueError:
        try:
            naive = datetime.fromisoformat(dt_str)
        except ValueError:
            return None

    subsec = _clean_str(subsec_raw)
    if subsec and subsec.isdigit():
        naive = naive.replace(microsecond=int(subsec[:6].ljust(6, "0")))

    if naive.tzinfo is not None:
        return naive.astimezone(timezone.utc)

    offset = _clean_str(offset_raw)
    if offset:
        norm = _ISO_OFFSET_NO_COLON.sub(r"\1:\2", offset)
        try:
            aware = datetime.fromisoformat(f"{naive.isoformat()}{norm}")
            return aware.astimezone(timezone.utc)
        except ValueError:
            pass

    return naive.replace(tzinfo=ZoneInfo(concert_tz)).astimezone(timezone.utc)


def parse_quicktime_datetime(raw: str | None, concert_tz: str) -> datetime | None:
    """Parses QuickTime creationdate / creation_time into UTC; ignores muxer zero-epochs (1904 / 1970)."""
    s = _clean_str(raw)
    if not s:
        return None
    norm = s.replace("Z", "+00:00")
    norm = _ISO_OFFSET_NO_COLON.sub(r"\1:\2", norm)
    try:
        dt = datetime.fromisoformat(norm)
    except ValueError:
        return None
    if dt.year in (1904, 1970) and dt.month == 1 and dt.day == 1:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=ZoneInfo(concert_tz))
    return dt.astimezone(timezone.utc)


def _sniff_container(path: Path) -> Literal["photo", "video"]:
    size = path.stat().st_size
    if size == 0:
        raise MediaValidationError("corrupt_file", "empty file")
    with path.open("rb") as fh:
        head = fh.read(64)

    if head.startswith(b"\xff\xd8\xff") or head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "photo"

    if len(head) >= 8 and head[4:8] in _QT_BOXES:
        if head[4:8] == b"ftyp":
            if len(head) < 12:
                raise MediaValidationError("corrupt_file", "truncated ftyp box")
            box_size = int.from_bytes(head[0:4], "big")
            end = min(len(head), box_size if box_size >= 16 else len(head))
            major = head[8:12]
            brands = {major} | {head[i:i + 4] for i in range(16, end - 3, 4)}
            if major in _HEIC_BRANDS or (major in {b"mif1", b"msf1"} and (brands & _HEIC_BRANDS)):
                return "photo"
            if major in _AVIF_BRANDS or (brands & _AVIF_BRANDS):
                raise MediaValidationError("unsupported_format", "AVIF image is not supported")
            if major in _AUDIO_ONLY_BRANDS:
                raise MediaValidationError("unsupported_format", f"audio-only brand {major!r}")
        return "video"

    raise MediaValidationError("unsupported_format", "unrecognized file header")


def _scale_filter(max_side: int) -> str:
    return f"scale='if(gte(iw,ih),min({max_side},iw),-2)':'if(gte(iw,ih),-2,min({max_side},ih))'"


def _save_photo_thumb(rgb: Image.Image, out_path: Path) -> None:
    thumb = rgb.copy()
    thumb.thumbnail((THUMB_MAX_SIDE, THUMB_MAX_SIDE), Image.Resampling.LANCZOS)
    thumb.save(out_path, format="JPEG", quality=85)


def _preprocess_photo(path: Path, workdir: Path, concert_tz: str) -> PreprocessResult:
    try:
        with Image.open(path) as img:
            fmt = (img.format or "").upper()
            if fmt not in _PHOTO_MIMES:
                raise MediaValidationError("unsupported_format", f"unsupported photo format: {fmt}")
            img.load()

            exif = img.getexif()
            make = _clean_str(exif.get(_TAG_MAKE))
            model = _clean_str(exif.get(_TAG_MODEL))
            orientation_raw = img.info.get("original_orientation") or exif.get(_TAG_ORIENTATION)
            orientation = int(orientation_raw) if isinstance(orientation_raw, int) else 1
            rotation = _ORIENTATION_ROTATION.get(orientation, 0)

            exif_ifd = exif.get_ifd(_EXIF_IFD) if exif else {}
            dt_orig = _clean_str(exif_ifd.get(_TAG_DATETIME_ORIGINAL))
            offset_orig = _clean_str(exif_ifd.get(_TAG_OFFSET_TIME_ORIGINAL))
            subsec_orig = _clean_str(exif_ifd.get(_TAG_SUBSEC_TIME_ORIGINAL))

            transposed = ImageOps.exif_transpose(img)
            rgb = transposed.convert("RGB")
            width, height = rgb.size
    except MediaValidationError:
        raise
    except Exception as exc:
        raise MediaValidationError("corrupt_file", f"photo decode failed: {exc}") from exc

    if width <= 0 or height <= 0:
        raise MediaValidationError("corrupt_file", "invalid photo dimensions")

    captured_at = parse_exif_datetime(dt_orig, offset_orig, subsec_orig, concert_tz)
    captured_at_source: Literal["exif"] | None = "exif" if captured_at is not None else None
    device_model = _combine_device(make, model)
    mime = _PHOTO_MIMES[fmt]

    meta: dict = {"format": fmt.lower()}
    if make:
        meta["make"] = make
    if model:
        meta["model"] = model
    if orientation != 1:
        meta["orientation"] = orientation
    if dt_orig:
        meta["date_time_original"] = dt_orig
    if offset_orig:
        meta["offset_time_original"] = offset_orig
    if subsec_orig:
        meta["sub_sec_time_original"] = subsec_orig

    proxy_path: Path | None = None
    proxy_name: str | None = None
    if fmt == "HEIF":
        proxy_path = workdir / "photo.jpg"
        rgb.save(proxy_path, format="JPEG", quality=92)
        proxy_name = "photo.jpg"

    thumbs_dir = workdir / "thumbs"
    thumbs_dir.mkdir(parents=True, exist_ok=True)
    thumb0 = thumbs_dir / "0.jpg"
    _save_photo_thumb(rgb, thumb0)

    return PreprocessResult(
        media_type="photo",
        mime=mime,
        captured_at=captured_at,
        captured_at_source=captured_at_source,
        device_model=device_model,
        duration_s=None,
        width=width,
        height=height,
        fps=None,
        rotation=rotation,
        meta=meta,
        proxy_path=proxy_path,
        proxy_derived_name=proxy_name,
        audio_path=None,
        thumb_paths=[thumb0],
    )


def _probe_json(path: Path) -> dict:
    proc = subprocess.run(
        [_bin("ffprobe"), "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path)],
        capture_output=True, text=True, check=False,
    )
    if proc.returncode != 0:
        raise MediaValidationError("corrupt_file", proc.stderr.strip() or "ffprobe failed")
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise MediaValidationError("corrupt_file", f"bad ffprobe json: {exc}") from exc


def _parse_fps(vstream: dict) -> float | None:
    for key in ("avg_frame_rate", "r_frame_rate"):
        raw = vstream.get(key)
        if raw and raw != "0/0":
            try:
                val = float(Fraction(raw))
                if 0 < val < 1000:
                    return round(val, 3)
            except (ValueError, ZeroDivisionError):
                continue
    return None


def _parse_video_rotation(vstream: dict) -> int:
    tags = {k.lower(): v for k, v in (vstream.get("tags") or {}).items()}
    if "rotate" in tags:
        try:
            return int(round(float(tags["rotate"]))) % 360
        except ValueError:
            pass
    for sd in vstream.get("side_data_list") or []:
        if "rotation" in sd:
            try:
                # Display matrix reports counter-clockwise degrees (e.g. -90 for 90 CW)
                return int(round(-float(sd["rotation"]))) % 360
            except ValueError:
                pass
    return 0


def _pick_tag(tags: dict[str, object], *names: str) -> str | None:
    lowered = {k.lower(): v for k, v in tags.items()}
    for name in names:
        if name.lower() in lowered:
            cleaned = _clean_str(lowered[name.lower()])
            if cleaned:
                return cleaned
    return None


def _preprocess_video(path: Path, workdir: Path, concert_tz: str, source: str) -> PreprocessResult:
    info = _probe_json(path)
    fmt = info.get("format") or {}
    fmt_names = {n.strip().lower() for n in (fmt.get("format_name") or "").split(",") if n.strip()}
    if not (fmt_names & {"mov", "mp4"}):
        raise MediaValidationError("unsupported_format", f"container {fmt.get('format_name')!r} not supported")

    streams = info.get("streams") or []
    vstreams = [
        s for s in streams
        if s.get("codec_type") == "video" and (s.get("disposition") or {}).get("attached_pic", 0) != 1
    ]
    astreams = [s for s in streams if s.get("codec_type") == "audio"]
    if not vstreams:
        if astreams:
            raise MediaValidationError("unsupported_format", "audio-only file")
        raise MediaValidationError("corrupt_file", "no video stream")

    vstream = vstreams[0]
    vcodec = (vstream.get("codec_name") or "").lower()
    if vcodec not in _SUPPORTED_VIDEO_CODECS:
        raise MediaValidationError("unsupported_format", f"video codec {vcodec!r} not supported")

    coded_w = int(vstream.get("width") or 0)
    coded_h = int(vstream.get("height") or 0)
    dur_raw = vstream.get("duration") or fmt.get("duration")
    try:
        duration_s = round(float(dur_raw), 3) if dur_raw is not None else 0.0
    except ValueError:
        duration_s = 0.0

    if coded_w <= 0 or coded_h <= 0 or duration_s <= 0:
        raise MediaValidationError("corrupt_file", "invalid video dimensions or duration")

    if source == "fan" and duration_s > FAN_MAX_DURATION_S:
        raise MediaValidationError("too_long", f"fan clip is {duration_s}s (> {FAN_MAX_DURATION_S}s)")

    rotation = _parse_video_rotation(vstream)
    width, height = (coded_h, coded_w) if rotation in (90, 270) else (coded_w, coded_h)
    fps = _parse_fps(vstream)

    # Explicit tag allowlist only (never copy raw format.tags, which can contain QuickTime GPS ISO6709!)
    fmt_tags = fmt.get("tags") or {}
    v_tags = vstream.get("tags") or {}
    merged_tags = {**v_tags, **fmt_tags}

    qt_creation = _pick_tag(merged_tags, "com.apple.quicktime.creationdate")
    std_creation = _pick_tag(merged_tags, "creation_time")
    raw_ts = qt_creation or std_creation
    captured_at = parse_quicktime_datetime(raw_ts, concert_tz)
    captured_at_source: Literal["quicktime"] | None = "quicktime" if captured_at is not None else None

    make = _pick_tag(merged_tags, "com.apple.quicktime.make", "make")
    model = _pick_tag(merged_tags, "com.apple.quicktime.model", "model")
    device_model = _combine_device(make, model)

    major_brand = (_pick_tag(fmt_tags, "major_brand") or "").strip().lower()
    mime = "video/quicktime" if major_brand == "qt" or path.suffix.lower() == ".mov" else "video/mp4"

    has_audio = len(astreams) > 0
    acodec = (astreams[0].get("codec_name") or "").lower() if has_audio else None

    # 1. Proxy video: H.264 yuv420p, long side <= 1920, constant 30 fps, rotation applied, metadata stripped
    proxy_path = workdir / "proxy.mp4"
    proxy_cmd = [
        _bin("ffmpeg"), "-v", "error", "-xerror", "-y", "-i", str(path),
        "-map", "0:v:0",
    ]
    if has_audio:
        proxy_cmd += ["-map", "0:a:0?", "-c:a", "aac", "-b:a", "128k", "-ac", "2"]
    else:
        proxy_cmd += ["-an"]
    proxy_cmd += [
        "-map_metadata", "-1",
        "-vf", _scale_filter(PROXY_MAX_SIDE),
        "-fps_mode", "cfr", "-r", str(PROXY_FPS),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        str(proxy_path),
    ]
    proc = subprocess.run(proxy_cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0 or not proxy_path.is_file() or proxy_path.stat().st_size == 0:
        raise MediaValidationError("corrupt_file", proc.stderr.strip() or "ffmpeg proxy failed")

    # Verify decoded duration matches container header (catches mdat-truncated faststart .mov/.mp4 files)
    proxy_info = _probe_json(proxy_path)
    proxy_dur = float((proxy_info.get("format") or {}).get("duration") or 0.0)
    if proxy_dur <= 0 or (duration_s >= 1.0 and proxy_dur < min(duration_s * 0.8, duration_s - 0.5)):
        raise MediaValidationError("corrupt_file", f"truncated stream: decoded {proxy_dur:.2f}s of {duration_s:.2f}s")

    # 2. Audio WAV mono 22.05 kHz for sync & crowd signals
    audio_path: Path | None = None
    if has_audio:
        wav_out = workdir / "audio.wav"
        wav_cmd = [
            _bin("ffmpeg"), "-v", "error", "-xerror", "-y", "-i", str(path),
            "-vn", "-map_metadata", "-1",
            "-ac", "1", "-ar", str(AUDIO_SR), "-c:a", "pcm_s16le",
            str(wav_out),
        ]
        wav_proc = subprocess.run(wav_cmd, capture_output=True, text=True, check=False)
        if wav_proc.returncode == 0 and wav_out.is_file() and wav_out.stat().st_size > 44:
            audio_path = wav_out
        else:
            has_audio = False
            acodec = None

    # 3. Preview thumbnails at the midpoint of every 2 s window (10 §7 step 6)
    thumbs_dir = workdir / "thumbs"
    thumbs_dir.mkdir(parents=True, exist_ok=True)
    thumb_paths: list[Path] = []
    max_seek = max(proxy_dur - 0.05, 0.0)
    for idx, t0, t1 in iter_windows(duration_s, WINDOW_S):
        mid = min(max((t0 + t1) / 2.0, 0.0), max_seek)
        thumb_out = thumbs_dir / f"{idx}.jpg"
        t_cmd = [
            _bin("ffmpeg"), "-v", "error", "-y",
            "-ss", f"{mid:.3f}", "-i", str(proxy_path),
            "-frames:v", "1", "-vf", _scale_filter(THUMB_MAX_SIDE),
            "-q:v", "4", "-map_metadata", "-1",
            str(thumb_out),
        ]
        subprocess.run(t_cmd, capture_output=True, text=True, check=False)
        if not thumb_out.is_file() or thumb_out.stat().st_size == 0:
            # Fallback slightly earlier if seeking right near EOF produced no frame
            fallback_t = max(min(t0, max_seek), 0.0)
            t_cmd[5] = f"{fallback_t:.3f}"
            subprocess.run(t_cmd, capture_output=True, text=True, check=False)
        if not thumb_out.is_file() or thumb_out.stat().st_size == 0:
            raise RuntimeError(f"failed to extract thumbnail {idx} at {mid:.3f}s")
        thumb_paths.append(thumb_out)

    meta: dict = {
        "video_codec": vcodec,
        "coded_width": coded_w,
        "coded_height": coded_h,
        "has_audio": has_audio,
    }
    if acodec:
        meta["audio_codec"] = acodec
    if make:
        meta["make"] = make
    if model:
        meta["model"] = model
    if qt_creation:
        meta["creationdate"] = qt_creation
    elif std_creation:
        meta["creation_time"] = std_creation

    return PreprocessResult(
        media_type="video",
        mime=mime,
        captured_at=captured_at,
        captured_at_source=captured_at_source,
        device_model=device_model,
        duration_s=duration_s,
        width=width,
        height=height,
        fps=fps,
        rotation=rotation,
        meta=meta,
        proxy_path=proxy_path,
        proxy_derived_name="proxy.mp4",
        audio_path=audio_path,
        thumb_paths=thumb_paths,
    )


def preprocess_file(path: Path | str, workdir: Path | str, *,
                    concert_tz: str = "Europe/Bucharest", source: str = "fan") -> PreprocessResult:
    """Inspects `path` by content, validates format/integrity/duration, extracts GPS-free metadata, and writes derived files."""
    src = Path(path)
    out = Path(workdir)
    out.mkdir(parents=True, exist_ok=True)
    kind = _sniff_container(src)
    if kind == "photo":
        return _preprocess_photo(src, out, concert_tz)
    return _preprocess_video(src, out, concert_tz, source)

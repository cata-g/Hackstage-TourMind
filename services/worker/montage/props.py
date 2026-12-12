"""Remotion props from an EDL and an audio plan (11 §10.5, TMM-09).

Keys inside the props are written `<bucket>/<object key>` (the first segment is the MinIO bucket), the same
convention as the examples in `contracts/json/examples/remotion_props.valid.json`.

Cut points come from the song's REAL downbeats, not from a fixed BPM: each shot starts on the nearest downbeat of
the timeline, so the cut lands within half a frame of it after rounding to frames.
"""
from __future__ import annotations

import json
import os
import statistics
from bisect import bisect_left
from pathlib import Path

from jsonschema import Draft202012Validator

OVERLAY_NAMES = {(1080, 1920): "overlay_9x16.png", (1920, 1080): "overlay_16x9.png"}


def bucket_key(bucket: str, key: str) -> str:
    return f"{bucket}/{key}"


def split_bucket_key(value: str) -> tuple[str, str]:
    bucket, _, key = value.partition("/")
    return bucket, key


def _contracts_dir() -> Path:
    return Path(os.environ.get("CONTRACTS_DIR") or Path(__file__).resolve().parents[3] / "contracts")


def validate_props(props: dict) -> dict:
    schema = json.loads((_contracts_dir() / "json" / "remotion_props.schema.json").read_text(encoding="utf-8"))
    errors = sorted(Draft202012Validator(schema).iter_errors(props), key=lambda e: list(e.path))
    if errors:
        raise ValueError("remotion props do not match the schema: " + "; ".join(
            f"{'/'.join(map(str, e.path)) or '<root>'}: {e.message}" for e in errors[:5]))
    return props


def timeline_beats(beats: list[float], origin_s: float, duration_s: float) -> list[float]:
    """Beats of the song expressed on the composition's timeline (seconds from its first frame)."""
    return [b - origin_s for b in beats if 0.0 <= b - origin_s <= duration_s]


def snap_to_beat(t: float, beats: list[float]) -> float:
    """The nearest beat if it is within half a beat interval, else `t` unchanged (no beats, or a gap in the grid)."""
    if len(beats) < 2:
        return t
    i = bisect_left(beats, t)
    nearest = min(beats[max(0, i - 1): i + 1], key=lambda b: abs(b - t))
    typical = statistics.median(b - a for a, b in zip(beats, beats[1:]))
    return nearest if abs(nearest - t) <= typical / 2 else t


def start_frames(shot_starts_s: list[float], beats: list[float], fps: int, total_frames: int) -> list[int]:
    """Strictly increasing start frames: shot 0 at 0, the others snapped to the beats."""
    frames = [0]
    for t in shot_starts_s[1:]:
        f = round(snap_to_beat(t, beats) * fps)
        frames.append(min(max(f, frames[-1] + 1), total_frames - 1))
    return frames


def overlay_key(tour_id: str, width: int, height: int, available: set[str]) -> str | None:
    """The tour's overlay for this format, or None: the composition then draws no overlay (11 §11 neutral default)."""
    name = OVERLAY_NAMES.get((width, height))
    return bucket_key("assets", f"tours/{tour_id}/assets/{name}") if name and name in available else None


def build_props(edl: dict, *, cut_keys: dict[int, str], photo_keys: dict[str, str], audio_key: str,
                audio_duration_s: float, timeline_beat_times: list[float], overlay: str | None = None) -> dict:
    """`audio_key` is the normalised, already trimmed audio in `renders` (starts at 0, gain 0)."""
    fps = edl["target"].get("fps", 30)
    total = round(audio_duration_s * fps)
    shots = edl["shots"]
    starts = start_frames([s["start_s"] for s in shots], timeline_beat_times, fps, total)
    out_shots = []
    for i, (shot, start) in enumerate(zip(shots, starts)):
        end = starts[i + 1] if i + 1 < len(starts) else total
        if shot["kind"] == "video":
            src = bucket_key("renders", cut_keys[i])
        else:
            src = photo_keys[shot["media_id"]]
        out_shots.append({"kind": shot["kind"], "src_key": src, "start_frame": start,
                          "duration_frames": end - start, "effect": shot["effect"]})
    props = {"fps": fps, "width": edl["target"]["width"], "height": edl["target"]["height"],
             "audio": {"key": bucket_key("renders", audio_key), "start_s": 0.0, "duration_s": audio_duration_s,
                       "gain_db": 0.0},
             "shots": out_shots}
    if overlay:
        props["overlay"] = {"key": overlay}
    if edl.get("cards"):
        props["cards"] = edl["cards"]
    return validate_props(props)

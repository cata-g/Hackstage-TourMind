"""Audio plan and normalisation for the montage (11 §9, TMM-08).

Live-sound results (personal clip, reels, default teaser) use the studio song when every clip of the segment is
synced by sound with confidence >= 0.8, otherwise the best fan audio from ONE clip that covers the whole segment.
Soundtrack results (aftermovie, long teaser) use the tour's song with a 1 s fade in and out. Every audio file is
normalised to -14 LUFS integrated with a true peak of at most -1 dBTP.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

import numpy as np

from worker.montage.tools import bin_path, ffmpeg, run

STUDIO_MIN_CONFIDENCE = 0.8
TARGET_LUFS = -14.0
TARGET_TP = -1.0
SOUNDTRACK_FADE_S = 1.0
CLIP_LEVEL = 0.99  # a sample at or above this level counts as a clipped peak


@dataclass(frozen=True)
class ClipInfo:
    """A clip used in the segment, as the montage graph knows it."""
    media_id: str
    sync_method: str | None
    sync_confidence: float | None
    covers_segment: bool  # the clip's concert interval contains the whole segment
    audio_key: str | None = None  # derived audio.wav of the clip
    clipped_peaks: int | None = None


@dataclass(frozen=True)
class AudioPlan:
    source: Literal["studio", "fan_clip", "soundtrack"]
    key: str
    media_id: str | None
    start_s: float  # offset in the audio file
    duration_s: float
    gain_db: float = 0.0
    fade_in_s: float = 0.0
    fade_out_s: float = 0.0
    reason: str = field(default="", compare=False)

    def to_edl(self) -> dict:
        out = {"source": self.source, "key": self.key, "media_id": self.media_id, "start_s": self.start_s,
               "duration_s": self.duration_s, "gain_db": self.gain_db}
        if self.fade_in_s:
            out["fade_in_s"] = self.fade_in_s
        if self.fade_out_s:
            out["fade_out_s"] = self.fade_out_s
        return out


def count_clipped_peaks(y: np.ndarray) -> int:
    return int(np.count_nonzero(np.abs(y) >= CLIP_LEVEL))


def studio_possible(clips: list[ClipInfo]) -> bool:
    return bool(clips) and all(
        c.sync_method == "audio_song" and (c.sync_confidence or 0.0) >= STUDIO_MIN_CONFIDENCE for c in clips)


def plan_audio(*, mode: Literal["live", "soundtrack"], clips: list[ClipInfo], song_key: str,
               song_start_s: float, duration_s: float) -> AudioPlan | None:
    """The audio of one result. `song_key` is the studio recording and `song_start_s` where the segment starts in it.

    Returns None when a live result has neither a usable studio match nor a clip covering the segment: the caller
    then shortens or drops the result (11 §18).
    """
    if mode == "soundtrack":
        return AudioPlan("soundtrack", song_key, None, song_start_s, duration_s,
                         fade_in_s=SOUNDTRACK_FADE_S, fade_out_s=SOUNDTRACK_FADE_S,
                         reason="soundtrack: the tour's song with fades")
    if studio_possible(clips):
        return AudioPlan("studio", song_key, None, song_start_s, duration_s,
                         reason=f"all {len(clips)} clips synced by sound at >= {STUDIO_MIN_CONFIDENCE}")
    covering = [c for c in clips if c.covers_segment and c.audio_key]
    if not covering:
        return None
    # highest sync confidence first, then the fewest clipped peaks (unknown counts as worst)
    best = min(covering, key=lambda c: (-(c.sync_confidence or 0.0),
                                        c.clipped_peaks if c.clipped_peaks is not None else 10**12))
    return AudioPlan("fan_clip", best.audio_key, best.media_id, 0.0, duration_s,
                     reason="best fan audio from a single clip covering the segment")


# --- normalisation -------------------------------------------------------------------------------

LIMITER_CEILING_DB = -2.0  # sample-peak ceiling of the limiter; leaves room for inter-sample peaks and the AAC encode
LUFS_TOLERANCE = 0.3
MAX_PASSES = 4


def measure_loudness(path: str | Path, start_s: float | None = None,
                     duration_s: float | None = None) -> tuple[float, float]:
    """(integrated LUFS, true peak dBTP) of a file or of a part of it, via ebur128."""
    cmd = [bin_path("ffmpeg"), "-hide_banner", "-nostdin"]
    if start_s is not None:
        cmd += ["-ss", f"{start_s:.3f}"]
    if duration_s is not None:
        cmd += ["-t", f"{duration_s:.3f}"]
    proc = run(cmd + ["-i", str(path), "-af", "ebur128=peak=true", "-f", "null", "-"])
    summary = proc.stderr[proc.stderr.rindex("Summary:"):]
    lufs = float(re.search(r"I:\s+(-?[\d.]+) LUFS", summary).group(1))
    peak = float(re.search(r"Peak:\s+(-?[\d.]+) dBFS", summary).group(1))
    return lufs, peak


def _filters(gain_db: float, plan: AudioPlan) -> str:
    ceiling = 10 ** (LIMITER_CEILING_DB / 20)
    af = f"volume={gain_db:.3f}dB,alimiter=limit={ceiling:.4f}:attack=5:release=80:level=false"
    if plan.fade_in_s:
        af += f",afade=t=in:st=0:d={plan.fade_in_s}"
    if plan.fade_out_s:
        af += f",afade=t=out:st={max(0.0, plan.duration_s - plan.fade_out_s):.3f}:d={plan.fade_out_s}"
    return af


def normalise_audio(src: str | Path, dst: str | Path, plan: AudioPlan) -> Path:
    """Cuts the planned segment out of `src` and brings it to -14 LUFS integrated with a true peak <= -1 dBTP.

    A gain is computed from the measured loudness and a limiter keeps the peaks under the ceiling; because limiting
    lowers the loudness again, the result is measured and the gain corrected until it is within 0.3 LU of the target
    (loudnorm alone cannot reach -14 LUFS on peaky material without breaking the peak limit). The WAV starts at 0 and
    lasts `plan.duration_s`, so the render uses it as is (start 0, gain 0).
    """
    lufs, _ = measure_loudness(src, plan.start_s, plan.duration_s)
    gain = TARGET_LUFS - lufs
    for _ in range(MAX_PASSES):
        ffmpeg("-ss", f"{plan.start_s:.3f}", "-t", f"{plan.duration_s:.3f}", "-i", str(src), "-af",
               _filters(gain, plan), "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", "-map_metadata", "-1", str(dst))
        out_lufs, out_peak = measure_loudness(dst)
        if abs(out_lufs - TARGET_LUFS) <= LUFS_TOLERANCE and out_peak <= TARGET_TP:
            break
        gain += TARGET_LUFS - out_lufs
    return Path(dst)

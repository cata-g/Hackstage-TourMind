"""Crowd reaction on the concert axis and per song (10 §10, TMI-11). Pure computation on window rows.

Every 10 s window of the concert gets components (volume, singing, density, motion), each normalised on the
concert's 5th-95th percentiles, a weighted `reaction` over the available components, a 3-window centred smoothing
(no min-max stretch, so peaks stay comparable across concerts) and a confidence from the number of sources.
"""
from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass

import numpy as np

WINDOW_S = 10.0
SMOOTHING_WINDOWS = 3
WEIGHTS = {"volume": 0.4, "singing": 0.3, "density": 0.2, "motion": 0.1}  # defaults, configurable (10 §10)
MIN_USERS = 3  # a song with fewer participants is `insufficient`
MIN_SPREAD = 1e-9


@dataclass(frozen=True)
class MediaWindow:
    """One 2 s row of `media_windows` with the participant who filmed it."""
    media_id: str
    participant: str  # fan_id, else user_id (pros, team), else the media id
    is_video: bool
    concert_t0: float
    crowd_volume: float | None
    singing: float | None = None
    motion: float | None = None

    @property
    def has_sound(self) -> bool:
        return self.is_video and self.crowd_volume is not None


@dataclass(frozen=True)
class PerformedSong:
    song_id: str
    start_t: float
    end_t: float


@dataclass(frozen=True)
class TimelineRow:
    t: float
    song_id: str | None
    reaction: float | None
    volume: float | None
    singing: float | None
    density: float | None
    motion: float | None
    n_sources: int
    confidence: str


@dataclass(frozen=True)
class ReactionRow:
    song_id: str
    mean: float | None
    peak: float | None
    t_peak: float | None
    n_clips: int
    n_users: int
    insufficient: bool


def confidence(n_sources: int) -> str:
    """10 §10.1: high >= 5, medium 3-4, low 1-2, none 0."""
    return "high" if n_sources >= 5 else "medium" if n_sources >= 3 else "low" if n_sources >= 1 else "none"


def _normalise(values: list[float | None]) -> list[float | None]:
    """(x - p5) / (p95 - p5) clamped to [0, 1]; a flat series carries no contrast and maps to 0.5."""
    present = [v for v in values if v is not None]
    if not present:
        return values
    lo, hi = (float(x) for x in np.percentile(present, [5, 95]))
    if hi - lo <= MIN_SPREAD:
        return [None if v is None else 0.5 for v in values]
    return [None if v is None else float(np.clip((v - lo) / (hi - lo), 0.0, 1.0)) for v in values]


def _smooth(values: list[float | None], width: int = SMOOTHING_WINDOWS) -> list[float | None]:
    """Centred moving average over the windows that have a value; empty windows stay empty."""
    half = width // 2
    out: list[float | None] = []
    for i, v in enumerate(values):
        if v is None:
            out.append(None)
            continue
        near = [x for x in values[max(0, i - half): i + half + 1] if x is not None]
        out.append(float(np.mean(near)))
    return out


def _mean(values: list[float]) -> float | None:
    return float(np.mean(values)) if values else None


def n_windows(performed: list[PerformedSong]) -> int:
    end = max((s.end_t for s in performed), default=0.0)
    return max(1, math.ceil(end / WINDOW_S)) if end > 0 else 0


def song_at(t: float, performed: list[PerformedSong]) -> str | None:
    for s in performed:
        if s.start_t <= t < s.end_t:
            return s.song_id
    return None


def compute_timeline(windows: list[MediaWindow], performed: list[PerformedSong],
                     weights: dict[str, float] | None = None) -> list[TimelineRow]:
    weights = weights or WEIGHTS
    count = n_windows(performed)
    if count == 0:
        return []
    bins: dict[int, list[MediaWindow]] = defaultdict(list)
    for w in windows:
        i = int(w.concert_t0 // WINDOW_S)
        if 0 <= i < count:
            bins[i].append(w)

    everyone = {w.participant for w in windows}
    raw: dict[str, list[float | None]] = {k: [] for k in ("volume", "singing", "motion", "density")}
    sources: list[int] = []
    for i in range(count):
        ws = bins.get(i, [])
        raw["volume"].append(_mean([w.crowd_volume for w in ws if w.crowd_volume is not None]))
        raw["singing"].append(_mean([w.singing for w in ws if w.singing is not None]))
        raw["motion"].append(_mean([w.motion for w in ws if w.motion is not None]))
        raw["density"].append(len({w.participant for w in ws}) / len(everyone) if ws and everyone else None)
        sources.append(len({w.participant for w in ws if w.has_sound}))

    comp = {k: _normalise(v) for k, v in raw.items()}
    combined: list[float | None] = []
    for i in range(count):
        parts = [(weights[k], comp[k][i]) for k in weights if comp[k][i] is not None]
        total = sum(w for w, _ in parts)
        # 10 §10.1 step 6: no source with sound in the window means no reaction (confidence 'none')
        combined.append(sum(w * v for w, v in parts) / total if parts and total and sources[i] > 0 else None)
    reaction = _smooth(combined)

    return [TimelineRow(t=i * WINDOW_S, song_id=song_at(i * WINDOW_S, performed), reaction=reaction[i],
                        volume=comp["volume"][i], singing=comp["singing"][i], density=comp["density"][i],
                        motion=comp["motion"][i], n_sources=sources[i], confidence=confidence(sources[i]))
            for i in range(count)]


def compute_reactions(timeline: list[TimelineRow], windows: list[MediaWindow],
                      performed: list[PerformedSong]) -> list[ReactionRow]:
    """One row per performed song (10 §10.2): mean weighted by n_sources, peak, participants and clips."""
    rows = []
    for s in performed:
        ws = [w for w in windows if s.start_t <= w.concert_t0 < s.end_t]
        tl = [r for r in timeline if r.song_id == s.song_id and r.n_sources >= 1 and r.reaction is not None]
        users = {w.participant for w in ws}
        weight = sum(r.n_sources for r in tl)
        peak = max(tl, key=lambda r: r.reaction, default=None)
        rows.append(ReactionRow(
            song_id=s.song_id,
            mean=sum(r.reaction * r.n_sources for r in tl) / weight if weight else None,
            peak=peak.reaction if peak else None, t_peak=peak.t if peak else None,
            n_clips=len({w.media_id for w in ws if w.is_video}), n_users=len(users),
            insufficient=len(users) < MIN_USERS))
    return rows

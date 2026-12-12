"""Plain data the montage nodes pass around (11 §4): no DB rows, no MinIO objects, easy to build in tests."""
from __future__ import annotations

from dataclasses import dataclass

STAGE_SHOTS = frozenset({"stage_wide", "stage_close"})
LIVE_OUTPUTS = frozenset({"personal_clip", "teaser", "reel"})  # live sound: multicam on the concert axis (11 §6)
SOUNDTRACK_OUTPUTS = frozenset({"aftermovie"})  # studio soundtrack: any placed window (11 §6)


@dataclass(frozen=True)
class FrameWindow:
    """One 2 s analysis row of `media_windows`; photos have a single row with t0 = t1 = 0."""
    t0: float
    t1: float
    concert_t0: float | None
    quality: float | None
    shot_type: str | None = None


@dataclass(frozen=True)
class Media:
    media_id: str
    type: str  # video | photo
    source: str  # fan | pro | team
    fan_id: str | None
    status: str  # placed | unplaced
    hidden: bool
    consent_promo: bool
    sync_confidence: float | None
    concert_offset_s: float | None  # where the media starts on the concert axis
    duration_s: float | None
    windows: tuple[FrameWindow, ...] = ()
    song_id: str | None = None


@dataclass(frozen=True)
class Section:
    start: float
    end: float
    label: str


@dataclass(frozen=True)
class SongTimeline:
    """A song with its beat grid (analysis.json); `start_t` is where it starts on the concert axis."""
    song_id: str
    ref: str
    title: str
    bpm: float | None
    duration_s: float
    start_t: float | None
    beats: tuple[float, ...]
    downbeats: tuple[float, ...]
    sections: tuple[Section, ...]

    def section_at(self, t: float) -> str:
        for s in self.sections:
            if s.start <= t < s.end:
                return s.label
        return self.sections[-1].label if self.sections and t >= self.sections[-1].end else "verse"

    def bar_s(self) -> float:
        gaps = [b - a for a, b in zip(self.downbeats, self.downbeats[1:])]
        if gaps:
            return sorted(gaps)[len(gaps) // 2]
        return 4 * 60.0 / (self.bpm or 120.0)


@dataclass(frozen=True)
class ReactionBin:
    """One 10 s row of `reaction_timeline`."""
    t: float
    reaction: float | None
    n_sources: int
    song_id: str | None = None


@dataclass(frozen=True)
class Slot:
    """A cut-grid cell between two downbeats; `start_s`/`end_s` are song time, `concert_t` only for live sound."""
    slot: int
    section: str
    beats: int
    start_s: float
    end_s: float
    concert_t: tuple[float, float] | None = None

    @property
    def duration_s(self) -> float:
        return self.end_s - self.start_s

    def to_json(self) -> dict:
        out: dict = {"slot": self.slot, "section": self.section, "beats": self.beats}
        if self.concert_t is not None:
            out["concert_t"] = [round(self.concert_t[0], 3), round(self.concert_t[1], 3)]
        return out


@dataclass(frozen=True)
class Segment:
    """The part of a song that goes into the result (11 §5)."""
    song_id: str
    start_s: float  # song time
    end_s: float
    score: float
    own_coverage: float | None = None  # share of the segment covered by the fan's own usable frames
    rule: str | None = None  # share | all_usable | best_effort (personal clip), None otherwise

    @property
    def duration_s(self) -> float:
        return self.end_s - self.start_s

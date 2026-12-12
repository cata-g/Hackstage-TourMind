"""The report figures (20 §4), computed by code from plain rows; no database, no LLM.

Everything here is deterministic and rounded the way the report shows it: reactions to 2 decimals, percentages to 1.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Iterable

PEAK_MIN_SOURCES = 3  # 20 §4.2: a peak needs at least 3 sources
PEAK_MIN_GAP_S = 60   # and at least 60 s between two marked peaks
PEAK_COUNT = 3
WINDOW_S = 10         # reaction_timeline windows (10 §10)


@dataclass(frozen=True)
class Window:
    t: float
    song_id: str | None
    reaction: float | None
    n_sources: int


@dataclass(frozen=True)
class Song:
    song_id: str
    position: int
    title: str
    start_t: float | None
    end_t: float | None
    mean: float | None
    peak: float | None
    t_peak: float | None
    n_clips: int
    n_users: int
    insufficient: bool

    @property
    def ranked(self) -> bool:
        """Only songs with enough data enter the mean of the night, the top and the weakest (20 §4.5)."""
        return not self.insufficient and self.mean is not None


def _r(value: float | None, digits: int) -> float | None:
    return None if value is None else round(float(value), digits)


def pct(part: float | None, whole: float | None) -> float | None:
    return None if part is None or not whole else round(100.0 * part / whole, 1)


def coverage_pct(windows: list[Window]) -> float | None:
    """Share of the concert's windows with at least one source (20 §4.1)."""
    return pct(sum(w.n_sources >= 1 for w in windows), len(windows)) if windows else None


def mean_reaction(songs: Iterable[Song]) -> float | None:
    """Equal-weight mean of the songs with enough data."""
    means = [s.mean for s in songs if s.ranked]
    return round(sum(means) / len(means), 2) if means else None


def find_peaks(windows: list[Window], titles: dict[str, str]) -> list[dict]:
    """The 3 marked peaks: highest windows with n_sources >= 3, each at least 60 s from a higher one."""
    candidates = sorted((w for w in windows if w.reaction is not None and w.n_sources >= PEAK_MIN_SOURCES),
                        key=lambda w: (-w.reaction, w.t))
    picked: list[Window] = []
    for w in candidates:
        if all(abs(w.t - p.t) >= PEAK_MIN_GAP_S for p in picked):
            picked.append(w)
            if len(picked) == PEAK_COUNT:
                break
    return [{"song": titles.get(w.song_id) if w.song_id else None, "t": w.t, "reaction": round(w.reaction, 3),
             "n_sources": w.n_sources} for w in picked]


def section_at(sections: list[dict], t_in_song: float) -> str | None:
    for s in sections:
        if float(s["start"]) <= t_in_song < float(s["end"]):
            return s["label"]
    return None


def moment_of_night(peaks: list[dict], songs: list[Song],
                    sections_for: Callable[[str], list[dict]]) -> dict | None:
    """The highest peak inside a song, with the section at the middle of its window (20 §4.4)."""
    by_title = {s.title: s for s in songs}
    for peak in peaks:
        song = by_title.get(peak["song"])
        if song is None:
            continue
        section = None
        if song.start_t is not None:
            section = section_at(sections_for(song.song_id), peak["t"] + WINDOW_S / 2 - song.start_t)
        return {"song": song.title, "section": section, "t": peak["t"], "reaction": peak["reaction"]}
    return None


def ranking(songs: list[Song]) -> tuple[list[str], list[str], bool]:
    """(top 3 best first, 2 weakest weakest first, the two weakest were played one after the other).

    Only songs with enough data; with fewer than 2 of them there is nothing to compare (20 §11)."""
    ranked = [s for s in songs if s.ranked]
    if len(ranked) < 2:
        return [], [], False
    best = sorted(ranked, key=lambda s: (-s.mean, s.position))[:PEAK_COUNT]
    rest = [s for s in ranked if s not in best]
    weakest = sorted(rest, key=lambda s: (s.mean, s.position))[:2]
    consecutive = len(weakest) == 2 and abs(weakest[0].position - weakest[1].position) == 1
    return [s.title for s in best], [s.title for s in weakest], consecutive


def song_rows(songs: list[Song]) -> list[dict]:
    return [{"position": s.position, "title": s.title, "start_t": _r(s.start_t, 3), "end_t": _r(s.end_t, 3),
             "mean": _r(s.mean, 2), "peak": _r(s.peak, 2), "t_peak": _r(s.t_peak, 3), "n_clips": s.n_clips,
             "n_users": s.n_users, "insufficient": s.insufficient} for s in songs]

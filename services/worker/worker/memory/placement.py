"""Placing media on the concert timeline (10 §8.1 step 1, §8.4, §8.5). Pure time arithmetic, no audio.

`concert_t` is seconds since the band walked on stage; `start_t` / `end_t` come from `setlist_performed`.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

CANDIDATE_WINDOW_S = 300  # compare a clip only with songs played within ±5 minutes of its estimated moment
ORDER_GAP_S = 60  # 10 §8.4 step 3: next song starts ~60 s after the previous one ends
PHOTO_EXIF_CONFIDENCE = 0.7
NO_AUDIO_EXIF_CONFIDENCE = 0.4  # placed for density, but below the 0.6 montage threshold (10 §16)


@dataclass(frozen=True)
class PerformedSong:
    song_id: str
    start_t: float
    end_t: float


@dataclass(frozen=True)
class TimePlacement:
    concert_t: float
    song_id: str | None  # None between songs (applause, talk)
    offset_in_song_s: float | None


def concert_t_of(captured_at: datetime, stage_start_utc: datetime) -> float:
    return (captured_at - stage_start_utc).total_seconds()


def concert_offset(start_t: float, offset_in_song_s: float) -> float:
    """10 §8.4: concert_offset_s = setlist_performed.start_t + offset_in_song_s."""
    return start_t + offset_in_song_s


def concert_end(performed: list[PerformedSong]) -> float:
    return max((s.end_t for s in performed), default=0.0)


def candidate_songs(performed: list[PerformedSong], estimated_concert_t: float | None) -> list[str]:
    """Songs to sync against (10 §8.1 step 1): those within ±5 min of the estimate, or the whole setlist."""
    if estimated_concert_t is None:
        return [s.song_id for s in performed]
    lo, hi = estimated_concert_t - CANDIDATE_WINDOW_S, estimated_concert_t + CANDIDATE_WINDOW_S
    near = [s.song_id for s in performed if s.start_t <= hi and s.end_t >= lo]
    return near or [s.song_id for s in performed]


def locate(concert_t: float, performed: list[PerformedSong]) -> TimePlacement | None:
    """Song and offset at a moment of the concert; None before the start or after the last song."""
    if concert_t < 0 or concert_t > concert_end(performed):
        return None
    for s in performed:
        if s.start_t <= concert_t <= s.end_t:
            return TimePlacement(concert_t, s.song_id, concert_t - s.start_t)
    return TimePlacement(concert_t, None, None)


def place_by_capture_time(captured_at: datetime | None, stage_start_utc: datetime,
                          performed: list[PerformedSong]) -> TimePlacement | None:
    """Photos (and soundless clips) placed by capture time (10 §8.5 step 1); None -> unplaced / outside_concert."""
    if captured_at is None:
        return None
    return locate(concert_t_of(captured_at, stage_start_utc), performed)


def starts_from_order(setlist: list[tuple[str, float]], known: dict[str, float]) -> list[PerformedSong]:
    """10 §8.4 step 3: song starts estimated from the setlist order (source = 'order').

    `setlist` is (song_id, duration_s) in performed order; `known` holds start_t values from the seed / manual
    entry, which are kept. Unknown songs start ORDER_GAP_S after the previous song ends.
    """
    out: list[PerformedSong] = []
    for song_id, duration in setlist:
        if song_id in known:
            start = known[song_id]
        else:
            start = out[-1].end_t + ORDER_GAP_S if out else 0.0
        out.append(PerformedSong(song_id, start, start + duration))
    return out

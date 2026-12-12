"""Cut grid (11 §5.5): cuts fall on downbeats; the default slot length depends on the section."""
from __future__ import annotations

from bisect import bisect_left

from montage.types import Segment, Slot, SongTimeline

# Bars per slot by section (11 §5.5: chorus 1-2, verse 2-4, intro and outro 4). The shortest end of each range is
# used for the choruses and verses (quick cuts on the high points); the director can still merge slots (11 §7.3).
BARS_PER_SLOT = {"chorus": 1, "verse": 2, "bridge": 2, "intro": 4, "outro": 4}
DEFAULT_BARS = 2
BEATS_PER_BAR = 4


def _beats_between(song: SongTimeline, a: float, b: float) -> int:
    n = sum(1 for t in song.beats if a - 1e-6 <= t < b - 1e-6)
    return n if n else max(1, round((b - a) / (60.0 / (song.bpm or 120.0))))


def build_even_slots(song: SongTimeline, segment: Segment, n: int) -> list[Slot]:
    """`n` slots of whole beats filling the segment, as even as the beats allow (the short aftermovie: one slot per
    file, so every file gets in). With fewer beats than files, one slot per beat."""
    beats = [b for b in song.beats if segment.start_s - 1e-6 <= b < segment.end_s - 1e-6]
    if not beats or beats[0] - segment.start_s > 1e-6:
        beats.insert(0, segment.start_s)
    n = max(1, min(n, len(beats)))
    per, extra = divmod(len(beats), n)
    slots: list[Slot] = []
    i = 0
    for k in range(n):
        size = per + (1 if k < extra else 0)
        start = beats[i]
        end = beats[i + size] if i + size < len(beats) else segment.end_s
        slots.append(Slot(slot=k, section=song.section_at(start + 1e-6), beats=size, start_s=start, end_s=end,
                          concert_t=None))
        i += size
    return slots


def build_slots(song: SongTimeline, segment: Segment, *, live: bool) -> list[Slot]:
    """Slots on the song's downbeats between `segment.start_s` and `segment.end_s`.

    A slot never crosses a section boundary; the last one ends exactly at the end of the segment. `concert_t`
    (live sound only) is the slot on the concert axis: `song.start_t + song time`.
    """
    bar = song.bar_s()
    downs = [d for d in song.downbeats if segment.start_s - 1e-6 <= d < segment.end_s - 1e-6]
    if not downs or downs[0] - segment.start_s > 1e-6:
        downs.insert(0, segment.start_s)
    boundaries = sorted({s.start for s in song.sections if segment.start_s < s.start < segment.end_s})

    slots: list[Slot] = []
    i = 0
    while i < len(downs):
        start = downs[i]
        section = song.section_at(start + 1e-6)
        bars = BARS_PER_SLOT.get(section, DEFAULT_BARS)
        j = min(i + bars, len(downs))
        end = downs[j] if j < len(downs) else min(segment.end_s, start + bars * bar)
        # do not cross a section boundary: cut at the next downbeat at or after it
        k = bisect_left(boundaries, start + 1e-6)
        if k < len(boundaries) and boundaries[k] < end - 1e-6:
            after = [d for d in downs[i + 1:] if d >= boundaries[k] - 1e-6]
            end = after[0] if after else boundaries[k]
        end = min(end, segment.end_s)
        if end - start < 1e-3:
            break
        concert_t = (song.start_t + start, song.start_t + end) if live and song.start_t is not None else None
        slots.append(Slot(slot=len(slots), section=section, beats=_beats_between(song, start, end),
                          start_s=start, end_s=end, concert_t=concert_t))
        i = next((n for n, d in enumerate(downs) if d >= end - 1e-6), len(downs))
    return slots

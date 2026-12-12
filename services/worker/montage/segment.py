"""Which part of the concert goes into the result (11 §5).

Personal clip (§5.1): 30-60 s of ONE song, cut on bar boundaries, scored by reaction x the fan's best frame quality,
+20% when it contains a chorus, and the fan's own frames must cover at least 60% of it. Teaser (§5.3): the moment of
the night. Aftermovie (§5.4): the studio soundtrack cut at a section boundary between 150 and 210 s.
"""
from __future__ import annotations

from bisect import bisect_left, bisect_right

from montage.types import Media, ReactionBin, Segment, SongTimeline

MIN_QUALITY = 0.35  # 11 §6
MIN_SYNC_VIDEO = 0.6
MIN_SEGMENT_S = 30.0
MAX_SEGMENT_S = 60.0
OWN_SHARE_MIN = 0.6
CHORUS_BONUS = 1.2
REACTION_WINDOW_S = 10.0
TEASER_S = 12.0  # 15 s teaser = 12 s of the moment + a 3 s end card (§5.3)
TEASER_MIN_SOURCES = 3
AFTERMOVIE_RANGE_S = (150.0, 210.0)
AFTERMOVIE_TARGET_S = 180.0
SHORT_S = 15.0  # the short aftermovie (story): a quick tour of all the material on the song's hook


def fan_frames(song: SongTimeline, media: list[Media]) -> list[tuple[float, float, float]]:
    """The given media's usable frames on this song, as (start, end, quality) in song time."""
    if song.start_t is None:
        return []
    out = []
    for m in media:
        if m.type != "video" or m.status != "placed" or m.song_id != song.song_id:
            continue
        if m.sync_confidence is None or m.sync_confidence < MIN_SYNC_VIDEO or m.hidden:
            continue
        for w in m.windows:
            if w.concert_t0 is None or w.quality is None or w.quality < MIN_QUALITY:
                continue
            a = w.concert_t0 - song.start_t
            out.append((a, a + (w.t1 - w.t0), w.quality))
    return sorted(out)


def _union_s(frames: list[tuple[float, float, float]], lo: float, hi: float) -> float:
    total, edge = 0.0, lo
    for a, b, _ in frames:
        a, b = max(a, edge, lo), min(b, hi)
        if b > a:
            total += b - a
            edge = b
    return total


def _chorus_overlap_s(song: SongTimeline, lo: float, hi: float) -> float:
    return sum(max(0.0, min(s.end, hi) - max(s.start, lo)) for s in song.sections if s.label == "chorus")


def _score(song: SongTimeline, frames: list[tuple[float, float, float]], bins: dict[float, float | None],
           lo: float, hi: float) -> float:
    """Sum over the 10 s windows of reaction x the fan's best frame quality, weighted by how much of the window the
    segment covers; x1.2 when the segment contains a chorus (at least one bar of it)."""
    total = 0.0
    c0, c1 = song.start_t + lo, song.start_t + hi
    t = (c0 // REACTION_WINDOW_S) * REACTION_WINDOW_S
    while t < c1:
        overlap = min(c1, t + REACTION_WINDOW_S) - max(c0, t)
        reaction = bins.get(t) or 0.0
        if overlap > 0 and reaction > 0:
            best = max((q for a, b, q in frames if song.start_t + b > t and song.start_t + a < t + REACTION_WINDOW_S),
                       default=0.0)
            total += (overlap / REACTION_WINDOW_S) * reaction * best
        t += REACTION_WINDOW_S
    if _chorus_overlap_s(song, lo, hi) >= song.bar_s():
        total *= CHORUS_BONUS
    return total


def _bounds(song: SongTimeline) -> tuple[list[float], list[float]]:
    starts = [d for d in song.downbeats if 0.0 <= d < song.duration_s]
    ends = sorted({*starts, *(s.end for s in song.sections if s.end <= song.duration_s), song.duration_s})
    return starts, ends


def _snap_to_bars(song: SongTimeline, lo: float, hi: float) -> tuple[float, float]:
    """Widen [lo, hi] to the surrounding downbeats (11 §5.1: cuts on bar boundaries)."""
    before = [d for d in song.downbeats if d <= lo + 1e-6]
    after = [d for d in song.downbeats if d >= hi - 1e-6]
    return (before[-1] if before else lo), (after[0] if after else min(hi, song.duration_s))


def _extend_to_min(song: SongTimeline, lo: float, hi: float, minimum: float) -> tuple[float, float]:
    """Grow [lo, hi] by whole bars (alternating sides) until it lasts `minimum`, staying inside the song."""
    lo, hi = _snap_to_bars(song, lo, hi)
    bar = song.bar_s()
    while hi - lo < minimum:
        grew = False
        if lo - bar >= 0.0:
            lo, grew = lo - bar, True
        if hi - lo < minimum and hi + bar <= song.duration_s:
            hi, grew = hi + bar, True
        if not grew:
            break
    return lo, hi


def select_personal_segment(song: SongTimeline, fan_media: list[Media], reaction_bins: list[ReactionBin],
                            *, min_s: float = MIN_SEGMENT_S, max_s: float = MAX_SEGMENT_S) -> Segment | None:
    """Best personal-clip segment on one song, or None when the fan has no usable frame on it."""
    frames = fan_frames(song, fan_media)
    if not frames or song.start_t is None:
        return None
    bins = {b.t: b.reaction for b in reaction_bins}
    starts, ends = _bounds(song)

    scored: list[tuple[float, float, float, float]] = []  # (coverage, score, start, end)
    for s in starts:
        for e in ends[bisect_left(ends, s + min_s - 1e-6): bisect_right(ends, s + max_s + 1e-6)]:
            cov = _union_s(frames, s, e) / (e - s)
            scored.append((cov, _score(song, frames, bins, s, e), s, e))

    usable = _union_s(frames, frames[0][0], frames[-1][1])
    if usable < min_s and frames[-1][1] - frames[0][0] <= max_s:
        # 11 §5.1: under 30 s of the fan's own footage (whatever the share): all of it goes in, completed with
        # others' angles up to 30 s, and the 60% rule is replaced by "every usable frame of the fan goes in"
        lo, hi = _extend_to_min(song, max(0.0, frames[0][0]), min(song.duration_s, frames[-1][1]), min_s)
        return Segment(song.song_id, lo, hi, _score(song, frames, bins, lo, hi), _union_s(frames, lo, hi) / (hi - lo),
                       "all_usable")

    share = [c for c in scored if c[0] >= OWN_SHARE_MIN]
    if share:
        cov, score, s, e = max(share, key=lambda c: (c[1], c[0]))
        return Segment(song.song_id, s, e, score, cov, "share")

    if scored:
        cov, score, s, e = max(scored, key=lambda c: (c[0], c[1]))
        return Segment(song.song_id, s, e, score, cov, "best_effort")
    return None


def select_personal(songs: list[SongTimeline], fan_media: list[Media], reaction_bins: list[ReactionBin],
                    ) -> tuple[SongTimeline, Segment] | None:
    """One song only (11 §5.1): the song whose best segment meets the 60% rule first, then scores highest."""
    best: tuple[tuple[bool, float], SongTimeline, Segment] | None = None
    for song in songs:
        seg = select_personal_segment(song, fan_media, reaction_bins)
        if seg is None:
            continue
        key = (seg.rule == "share", seg.score)
        if best is None or key > best[0]:
            best = (key, song, seg)
    return None if best is None else (best[1], best[2])


def own_share_min(segment: Segment) -> float:
    """What the director must guarantee for the fan's own media (V3, `rules.own_share_min`)."""
    if segment.rule == "share":
        return OWN_SHARE_MIN
    if segment.rule == "best_effort" and segment.own_coverage is not None:
        return int(segment.own_coverage * 100) / 100
    return 0.0  # all_usable: every usable frame of the fan goes in instead of a share


def moment_of_night(bins: list[ReactionBin], min_sources: int = TEASER_MIN_SOURCES) -> ReactionBin | None:
    """The absolute peak of the reaction curve with enough sources (11 §5.3)."""
    ok = [b for b in bins if b.reaction is not None and b.n_sources >= min_sources and b.song_id]
    return max(ok, key=lambda b: (b.reaction, -b.t), default=None)


def teaser_segment(song: SongTimeline, peak: ReactionBin) -> Segment:
    """12 s around the moment of the night, cut on bars (the 3 s end card is added by the renderer)."""
    centre = peak.t + REACTION_WINDOW_S / 2 - (song.start_t or 0.0)
    lo = max(0.0, centre - TEASER_S / 2)
    downs = [d for d in song.downbeats if d <= lo + 1e-6]
    lo = downs[-1] if downs else lo
    hi = min(song.duration_s, lo + TEASER_S)
    return Segment(song.song_id, lo, hi, peak.reaction or 0.0)


def short_segment(song: SongTimeline, length_s: float = SHORT_S) -> Segment:
    """`length_s` of the soundtrack from its first chorus (the hook), from a downbeat at or before it; from the start
    when no chorus is known. The end snaps to the beat closest to `length_s` later."""
    chorus = next((s.start for s in song.sections if s.label == "chorus"), 0.0)
    if chorus + length_s > song.duration_s:
        chorus = max(0.0, song.duration_s - length_s)
    start = max([d for d in song.downbeats if d <= chorus + 1e-6] or [0.0])
    ends = [b for b in song.beats if b > start] or [start + length_s]
    end = min(ends, key=lambda b: abs(b - (start + length_s)))
    return Segment(song.song_id, start, min(end, song.duration_s), 0.0)


def aftermovie_segment(song: SongTimeline) -> Segment:
    """The soundtrack from its start to the section boundary closest to 180 s within 150-210 s (11 §5.4)."""
    lo, hi = AFTERMOVIE_RANGE_S
    cuts = [s.end for s in song.sections if lo <= s.end <= hi and s.end <= song.duration_s]
    if cuts:
        end = min(cuts, key=lambda c: abs(c - AFTERMOVIE_TARGET_S))
    elif song.duration_s <= hi:
        end = song.duration_s  # a short song plays in full
    else:
        downs = [d for d in song.downbeats if lo <= d <= hi] or [AFTERMOVIE_TARGET_S]
        end = min(downs, key=lambda d: abs(d - AFTERMOVIE_TARGET_S))
    return Segment(song.song_id, 0.0, min(end, song.duration_s), 0.0)

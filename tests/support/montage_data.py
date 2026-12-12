"""Synthetic songs, clips and reaction curves for the montage tests (no DB, no audio)."""
from __future__ import annotations

from montage.types import FrameWindow, Media, ReactionBin, Section, SongTimeline

START_T = 1000.0  # where the song starts on the concert axis
# 120 bpm: a beat every 0.5 s, a bar (downbeat) every 2 s
SECTIONS = (("intro", 0, 16), ("verse", 16, 60), ("chorus", 60, 90), ("verse", 90, 120),
            ("chorus", 120, 150), ("bridge", 150, 175), ("outro", 175, 200))


def make_song(song_id="song-1", *, start_t: float | None = START_T, duration=200.0, sections=SECTIONS) -> SongTimeline:
    return SongTimeline(
        song_id=song_id, ref=song_id, title=f"Title {song_id}", bpm=120.0, duration_s=duration, start_t=start_t,
        beats=tuple(i * 0.5 for i in range(int(duration / 0.5))), downbeats=tuple(i * 2.0 for i in range(int(duration / 2))),
        sections=tuple(Section(float(a), float(b), label) for label, a, b in sections))


def windows(song_from: float, song_to: float, *, start_t: float | None = START_T, quality=0.8, shot=None):
    """2 s windows of a clip that covers [song_from, song_to] of the song; `t0` counts from the clip start."""
    return tuple(FrameWindow(t0=k * 2.0, t1=k * 2.0 + 2.0, concert_t0=(start_t or 0) + song_from + k * 2.0,
                             quality=quality, shot_type=shot)
                 for k in range(int((song_to - song_from) / 2)))


def clip(media_id, fan_id, song_from, song_to, *, song_id="song-1", source="fan", consent=True, hidden=False,
         sync=0.9, quality=0.8, shot=None, start_t=START_T) -> Media:
    return Media(media_id=media_id, type="video", source=source, fan_id=fan_id, status="placed", hidden=hidden,
                 consent_promo=consent, sync_confidence=sync, concert_offset_s=start_t + song_from,
                 duration_s=float(song_to - song_from), song_id=song_id,
                 windows=windows(song_from, song_to, start_t=start_t, quality=quality, shot=shot))


def photo(media_id, fan_id, song_time, *, source="fan", consent=True, status="placed", sync=0.7, quality=0.8,
          hidden=False, start_t=START_T) -> Media:
    placed = status == "placed"
    return Media(media_id=media_id, type="photo", source=source, fan_id=fan_id, status=status, hidden=hidden,
                 consent_promo=consent, sync_confidence=sync if placed else None,
                 concert_offset_s=start_t + song_time if placed else None, duration_s=None,
                 windows=(FrameWindow(0.0, 0.0, start_t + song_time if placed else None, quality, None),))


def reaction_bins(*, base=0.4, peaks: dict[float, float] | None = None, start_t=START_T, duration=200.0,
                  n_sources=6, song_id="song-1") -> list[ReactionBin]:
    """A reaction every 10 s over the song; `peaks` maps song time to a reaction."""
    peaks = peaks or {}
    out = []
    for k in range(int(duration // 10)):
        t = start_t + k * 10.0
        out.append(ReactionBin(t=t, reaction=peaks.get(k * 10.0, base), n_sources=n_sources, song_id=song_id))
    return out

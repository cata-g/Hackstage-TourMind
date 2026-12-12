"""`load_context` (11 §4 step 1): what the montage nodes read from Postgres and MinIO, as plain data."""
from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass, field

import librosa
import psycopg
from minio.error import S3Error

from montage.types import FrameWindow, Media, ReactionBin, Section, SongTimeline
from worker.memory.features import SR
from worker.memory.songs import analyze

_CONCERT = """
SELECT c.tour_id, c.data_label, t.aftermovie_song_id
FROM concerts c JOIN tours t ON t.id = c.tour_id WHERE c.id = %s
"""
_SONGS = """
SELECT s.id, s.ref, s.title, s.duration_s, s.bpm, s.analysis_key, s.reference_audio_key, sp.start_t
FROM songs s LEFT JOIN setlist_performed sp ON sp.song_id = s.id AND sp.concert_id = %(c)s
WHERE s.tour_id = %(t)s AND (sp.concert_id IS NOT NULL OR s.id = %(a)s)
ORDER BY sp.position NULLS LAST
"""
_MEDIA = """
SELECT id, type, source, fan_id, status, hidden, consent_promo, sync_confidence, concert_offset_s, duration_s, song_id
FROM media WHERE concert_id = %s AND status IN ('placed', 'unplaced')
"""
_WINDOWS = """
SELECT media_id, t0, t1, concert_t0, quality, shot_type FROM media_windows WHERE concert_id = %s ORDER BY media_id, t0
"""
_TIMELINE = "SELECT t, reaction, n_sources, song_id FROM reaction_timeline WHERE concert_id = %s ORDER BY t"


@dataclass
class Context:
    concert_id: str
    tour_id: str
    data_label: str
    aftermovie_song_id: str | None
    songs: dict[str, SongTimeline] = field(default_factory=dict)  # performed songs + the aftermovie soundtrack
    bins: list[ReactionBin] = field(default_factory=list)
    media: list[Media] = field(default_factory=list)


def _f(v) -> float | None:
    return None if v is None else float(v)


def _read_json(mc, bucket: str, key: str) -> dict | None:
    try:
        resp = mc.get_object(bucket, key)
    except S3Error as exc:
        if exc.code in ("NoSuchKey", "NoSuchBucket"):
            return None
        raise
    try:
        return json.loads(resp.read())
    finally:
        resp.close()
        resp.release_conn()


def _analysis(mc, analysis_key: str | None, audio_key: str | None) -> dict:
    """analysis.json, or (11 §18: a soundtrack without analysis) beats from librosa on the reference audio."""
    doc = _read_json(mc, "reference", analysis_key) if analysis_key else None
    if doc is not None:
        return doc
    if not audio_key:
        raise ValueError("song has neither analysis.json nor reference audio: run analyze_song first")
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "reference.wav")
        mc.fget_object("reference", audio_key, path)
        y, _ = librosa.load(path, sr=SR, mono=True)
        return analyze(y)


def _song(mc, row) -> SongTimeline:
    song_id, ref, title, duration, bpm, analysis_key, audio_key, start_t = row
    a = _analysis(mc, analysis_key, audio_key)
    return SongTimeline(
        song_id=str(song_id), ref=ref, title=title, bpm=_f(bpm) or a.get("bpm"),
        duration_s=float(a.get("duration_s") or duration), start_t=_f(start_t),
        beats=tuple(a.get("beats", ())), downbeats=tuple(a.get("downbeats", ())),
        sections=tuple(Section(float(s["start"]), float(s["end"]), s["label"]) for s in a.get("sections", ())))


def load_context(conn: psycopg.Connection, mc, concert_id: str) -> Context:
    row = conn.execute(_CONCERT, (concert_id,)).fetchone()
    if row is None:
        raise ValueError(f"concert {concert_id} not found")
    tour_id, data_label, soundtrack = str(row[0]), row[1], None if row[2] is None else str(row[2])
    ctx = Context(concert_id=str(concert_id), tour_id=tour_id, data_label=data_label, aftermovie_song_id=soundtrack)

    for r in conn.execute(_SONGS, {"c": concert_id, "t": tour_id, "a": soundtrack}).fetchall():
        ctx.songs[str(r[0])] = _song(mc, r)

    windows: dict[str, list[FrameWindow]] = {}
    for mid, t0, t1, ct0, quality, shot in conn.execute(_WINDOWS, (concert_id,)):
        windows.setdefault(str(mid), []).append(FrameWindow(float(t0), float(t1), _f(ct0), _f(quality), shot))
    for (mid, mtype, source, fan_id, status, hidden, consent, sync, offset, duration, song_id
         ) in conn.execute(_MEDIA, (concert_id,)):
        ctx.media.append(Media(
            media_id=str(mid), type=mtype, source=source, fan_id=None if fan_id is None else str(fan_id),
            status=status, hidden=hidden, consent_promo=consent, sync_confidence=_f(sync),
            concert_offset_s=_f(offset), duration_s=_f(duration), song_id=None if song_id is None else str(song_id),
            windows=tuple(windows.get(str(mid), ()))))

    ctx.bins = [ReactionBin(t=float(t), reaction=_f(r), n_sources=n, song_id=None if sid is None else str(sid))
                for t, r, n, sid in conn.execute(_TIMELINE, (concert_id,))]
    return ctx


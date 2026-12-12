"""`media_windows` rows (10 §9, TMI-10): analysis of a placed media, storage and concert-wide normalisation.

Raw values live in `media.meta["signals"]` (no GPS, only measurements). Scores in `media_windows` are recomputed
on the concert's percentiles after every analysis, so they stay comparable as more media arrive.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path

import librosa
import psycopg
from minio.error import S3Error
from psycopg.types.json import Jsonb

from worker.memory import signals
from worker.memory.features import SR

log = logging.getLogger("worker.windows")


def section_at(sections: list[dict], t: float) -> str | None:
    for s in sections:
        if s["start"] <= t < s["end"]:
            return s["label"]
    return None


def _json(mc, bucket: str, key: str) -> dict | None:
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


def _song_row(conn: psycopg.Connection, song_id: str) -> tuple[str | None, str | None]:
    row = conn.execute("SELECT reference_audio_key, analysis_key FROM songs WHERE id = %s", (song_id,)).fetchone()
    return (row[0], row[1]) if row else (None, None)


def analyze(res, raw_path: Path, outcome, *, mc, conn: psycopg.Connection, tmp_dir: Path):
    """(raw windows, song sections) of a placed media; empty when there is nothing to analyse."""
    sections: list[dict] = []
    ref_key = None
    if outcome.song_id:
        ref_key, analysis_key = _song_row(conn, outcome.song_id)
        if analysis_key:
            sections = (_json(mc, "reference", analysis_key) or {}).get("sections", [])

    if res.media_type == "photo":
        return signals.analyze_photo(res.proxy_path or raw_path), sections
    if not res.proxy_path or not res.duration_s:
        return [], sections

    audio = ref = None
    if res.audio_path and outcome.has_usable_audio is not False:
        audio = librosa.load(str(res.audio_path), sr=SR, mono=True)[0]
        if ref_key and outcome.sync_method == "audio_song":
            ref_path = tmp_dir / "reference.wav"
            mc.fget_object("reference", ref_key, str(ref_path))
            ref = librosa.load(str(ref_path), sr=SR, mono=True)[0]
    return signals.analyze_video(res.proxy_path, float(res.duration_s), audio=audio, ref=ref,
                                 ref_offset_s=outcome.offset_in_song_s if ref is not None else None), sections


def store(conn: psycopg.Connection, *, media_id: str, concert_id: str, outcome, raws: list[signals.RawWindow],
          sections: list[dict]) -> None:
    """Replaces the media's windows; scores stay NULL until `renormalize_concert`."""
    conn.execute("DELETE FROM media_windows WHERE media_id = %s", (media_id,))
    for w in raws:
        concert_t0 = None if outcome.concert_offset_s is None else round(outcome.concert_offset_s + w.t0, 3)
        section = None
        if outcome.offset_in_song_s is not None:
            section = section_at(sections, outcome.offset_in_song_s + (w.t0 + w.t1) / 2)
        conn.execute(
            """INSERT INTO media_windows (media_id, concert_id, t0, t1, concert_t0, song_id, section, exposure)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
            (media_id, concert_id, w.t0, w.t1, concert_t0, outcome.song_id, section, w.exposure))
    conn.execute(
        "UPDATE media SET analyzed_at = now(), meta = meta || %s WHERE id = %s",
        (Jsonb({"signals": [w.to_json() for w in raws]}), media_id))


def renormalize_concert(conn: psycopg.Connection, concert_id: str) -> int:
    """Recomputes blur, shake, quality and crowd_volume for every window of the concert; returns the row count."""
    rows = conn.execute(
        "SELECT id, meta -> 'signals' FROM media WHERE concert_id = %s AND meta ? 'signals'", (concert_id,)).fetchall()
    keyed: list[tuple[str, signals.RawWindow]] = []
    for media_id, raw in rows:
        keyed += [(str(media_id), signals.RawWindow(**{k: w.get(k) for k in
                  ("t0", "t1", "blur_var", "shake", "exposure", "crowd_rel")})) for w in raw]
    if not keyed:
        return 0
    scores = signals.normalize_concert([w for _, w in keyed])
    with conn.cursor() as cur:
        cur.executemany(
            """UPDATE media_windows SET blur = %s, shake = %s, quality = %s, crowd_volume = %s, exposure = %s
               WHERE media_id = %s AND t0 = %s""",
            [(s.blur, s.shake, s.quality, s.crowd_volume, s.exposure, media_id, w.t0)
             for (media_id, w), s in zip(keyed, scores)])
    return len(keyed)

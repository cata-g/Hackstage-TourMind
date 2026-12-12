"""Job `ingest_media` (10 §7, §8, §11, §16; #20, #21): pre-processing, audio sync, and timeline placement."""
from __future__ import annotations

import hashlib
import logging
import os
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Literal
from zoneinfo import ZoneInfo

import librosa
import psycopg
from minio.error import S3Error
from psycopg.types.json import Jsonb
from tourmind_common import events, jobs, keys
from tourmind_common.clock import DEFAULT_TZ
from tourmind_common.jobs import Job, register
from tourmind_common.storage import client_from_env

from worker.memory import placement, sync, windows
from worker.memory.features import SR, SyncFeatures
from worker.memory.preprocess import MediaValidationError, PreprocessResult, preprocess_file

log = logging.getLogger("worker.ingest")


@dataclass(frozen=True)
class PlacementOutcome:
    status: Literal["placed", "unplaced"]
    error: str | None = None
    song_id: str | None = None
    offset_in_song_s: float | None = None
    concert_offset_s: float | None = None
    sync_method: str | None = None
    sync_confidence: float | None = None
    has_usable_audio: bool | None = None


def _sha256_and_size(path: Path) -> tuple[str, int]:
    h = hashlib.sha256()
    total = 0
    with path.open("rb") as fh:
        while chunk := fh.read(1024 * 1024):
            h.update(chunk)
            total += len(chunk)
    return h.hexdigest(), total


def _publish_media(conn: psycopg.Connection, *, media_id: str, concert_id: str,
                   fan_id: str | None, status: str, error: str | None = None, **extra) -> None:
    events.publish(
        conn, "media",
        id=str(media_id),
        concert_id=str(concert_id),
        fan_id=str(fan_id) if fan_id else None,
        status=status,
        error=error,
        **extra,
    )


def _mark_failed(conn: psycopg.Connection, *, media_id: str, concert_id: str,
                 fan_id: str | None, error: str, sha256: str | None = None,
                 size_bytes: int | None = None) -> None:
    with conn.transaction():
        conn.execute(
            """UPDATE media
                  SET status = 'failed',
                      error = %s,
                      sha256 = COALESCE(%s, sha256),
                      size_bytes = COALESCE(%s, size_bytes)
                WHERE id = %s""",
            (error, sha256, size_bytes, media_id),
        )
        _publish_media(conn, media_id=media_id, concert_id=concert_id, fan_id=fan_id,
                       status="failed", error=error)


def _load_timeline(conn: psycopg.Connection, concert_id: str,
                   tz: str) -> tuple[str, datetime, str, list[placement.PerformedSong]]:
    """Returns (tour_id, stage_start_utc, data_label, performed_songs), bootstrapping 'order' starts if needed."""
    row = conn.execute(
        "SELECT tour_id, date, stage_time_local, stage_start_utc, data_label FROM concerts WHERE id = %s",
        (concert_id,),
    ).fetchone()
    if row is None:
        raise ValueError(f"concert {concert_id} not found")
    tour_id, c_date, c_stage_time, stage_start_utc, data_label = row
    if stage_start_utc is None:
        stage_start_utc = datetime.combine(c_date, c_stage_time, tzinfo=ZoneInfo(tz)).astimezone(timezone.utc)
        conn.execute(
            "UPDATE concerts SET stage_start_utc = %s WHERE id = %s AND stage_start_utc IS NULL",
            (stage_start_utc, concert_id),
        )

    perf_rows = conn.execute(
        "SELECT position, song_id, start_t, end_t FROM setlist_performed WHERE concert_id = %s ORDER BY position",
        (concert_id,),
    ).fetchall()
    planned_rows = conn.execute(
        """SELECT sl.position, sl.song_id, s.duration_s
             FROM setlist sl
             JOIN songs s ON s.id = sl.song_id
            WHERE sl.concert_id = %s
            ORDER BY sl.position""",
        (concert_id,),
    ).fetchall()

    if planned_rows:
        known = {str(r[1]): float(r[2]) for r in perf_rows if r[2] is not None}
        have_pos = {r[0] for r in perf_rows if r[2] is not None and r[3] is not None}
        ordered = placement.starts_from_order([(str(r[1]), float(r[2])) for r in planned_rows], known)
        for (pos, song_uuid, _), ps in zip(planned_rows, ordered):
            if pos not in have_pos:
                conn.execute(
                    """INSERT INTO setlist_performed (concert_id, position, song_id, start_t, end_t, source)
                       VALUES (%s, %s, %s, %s, %s, 'order')
                       ON CONFLICT (concert_id, position) DO UPDATE
                       SET start_t = COALESCE(setlist_performed.start_t, EXCLUDED.start_t),
                           end_t   = COALESCE(setlist_performed.end_t, EXCLUDED.end_t)""",
                    (concert_id, pos, song_uuid, ps.start_t, ps.end_t),
                )

    final_rows = conn.execute(
        """SELECT song_id, start_t, end_t
             FROM setlist_performed
            WHERE concert_id = %s AND start_t IS NOT NULL AND end_t IS NOT NULL
            ORDER BY start_t, position""",
        (concert_id,),
    ).fetchall()
    performed = [placement.PerformedSong(str(r[0]), float(r[1]), float(r[2])) for r in final_rows]
    return str(tour_id), stage_start_utc, str(data_label), performed


def _load_song_features(mc, tour_id: str, song_ids: Iterable[str],
                        tmp_dir: Path) -> dict[str, SyncFeatures]:
    loaded: dict[str, SyncFeatures] = {}
    for song_id in song_ids:
        npz_path = tmp_dir / f"song_{song_id}.sync.npz"
        if not npz_path.is_file():
            try:
                mc.fget_object("reference", keys.song_sync_key(tour_id, song_id), str(npz_path))
            except S3Error as exc:
                if exc.code in ("NoSuchKey", "NoSuchBucket"):
                    continue
                raise
        loaded[song_id] = SyncFeatures.load(npz_path)
    return loaded


def _place_media(res: PreprocessResult, *, mc, tour_id: str, stage_start_utc: datetime,
                 performed: list[placement.PerformedSong], tmp_dir: Path) -> PlacementOutcome:
    if res.media_type == "photo":
        if res.captured_at is None or not performed:
            return PlacementOutcome(status="unplaced", error=None)
        tp = placement.place_by_capture_time(res.captured_at, stage_start_utc, performed)
        if tp is None:
            return PlacementOutcome(status="unplaced", error="outside_concert")
        return PlacementOutcome(
            status="placed",
            song_id=tp.song_id,
            offset_in_song_s=round(tp.offset_in_song_s, 3) if tp.offset_in_song_s is not None else None,
            concert_offset_s=round(tp.concert_t, 3),
            sync_method="exif",
            sync_confidence=placement.PHOTO_EXIF_CONFIDENCE,
        )

    # Video: load 22.05 kHz mono audio and verify it carries signal above SILENCE_RMS
    y = librosa.load(str(res.audio_path), sr=SR, mono=True)[0] if res.audio_path else None
    usable_audio = y is not None and sync.has_audio(y)

    if not usable_audio:
        if res.captured_at is not None and performed:
            tp = placement.place_by_capture_time(res.captured_at, stage_start_utc, performed)
            if tp is not None:
                return PlacementOutcome(
                    status="placed",
                    song_id=tp.song_id,
                    offset_in_song_s=round(tp.offset_in_song_s, 3) if tp.offset_in_song_s is not None else None,
                    concert_offset_s=round(tp.concert_t, 3),
                    sync_method="exif",
                    sync_confidence=placement.NO_AUDIO_EXIF_CONFIDENCE,
                    has_usable_audio=False,
                )
            return PlacementOutcome(status="unplaced", error="outside_concert", has_usable_audio=False)
        return PlacementOutcome(status="unplaced", error="no_audio", has_usable_audio=False)

    estimated_ct = placement.concert_t_of(res.captured_at, stage_start_utc) if res.captured_at else None
    cand_ids = placement.candidate_songs(performed, estimated_ct)
    all_ids = [s.song_id for s in performed]

    clip_feats = sync.features(y)
    cand_feats = _load_song_features(mc, tour_id, cand_ids, tmp_dir)
    match = sync.best_song(clip_feats, cand_feats) if cand_feats else None

    if match is None or match[1].confidence < sync.PLACE_MIN_CONFIDENCE:
        extra_ids = [sid for sid in all_ids if sid not in set(cand_ids)]
        if extra_ids:
            extra_feats = _load_song_features(mc, tour_id, extra_ids, tmp_dir)
            merged = {**cand_feats, **extra_feats}
            if merged:
                match = sync.best_song(clip_feats, merged)

    by_song = {s.song_id: s for s in performed}
    if match is not None and match[1].confidence >= sync.PLACE_MIN_CONFIDENCE:
        matched_song_id, sync_res = match
        ps = by_song.get(matched_song_id)
        c_off = round(placement.concert_offset(ps.start_t, sync_res.offset_in_song_s), 3) if ps else None
        return PlacementOutcome(
            status="placed",
            song_id=matched_song_id,
            offset_in_song_s=round(sync_res.offset_in_song_s, 3),
            concert_offset_s=c_off,
            sync_method="audio_song",
            sync_confidence=round(sync_res.confidence, 4),
            has_usable_audio=True,
        )

    low_conf = round(match[1].confidence, 4) if match is not None else None
    if (
        estimated_ct is not None
        and performed
        and (
            estimated_ct < -placement.CANDIDATE_WINDOW_S
            or estimated_ct > placement.concert_end(performed) + placement.CANDIDATE_WINDOW_S
        )
    ):
        err = "outside_concert"
    else:
        err = "sync_low_confidence"
    return PlacementOutcome(status="unplaced", error=err, sync_confidence=low_conf, has_usable_audio=True)


@register("ingest_media")
def ingest_media(job: Job) -> None:
    media_id = str(job.payload["media_id"])
    mc = client_from_env()

    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as conn:
        row = conn.execute(
            """SELECT m.concert_id, m.fan_id, m.source, m.storage_key, m.original_filename, c.timezone
                 FROM media m
                 JOIN concerts c ON c.id = m.concert_id
                WHERE m.id = %s""",
            (media_id,),
        ).fetchone()
        if row is None:
            raise ValueError(f"media {media_id} not found")
        concert_id, fan_id, source, storage_key, orig_name, concert_tz = row
        concert_id_s = str(concert_id)
        fan_id_s = str(fan_id) if fan_id else None
        tz = concert_tz or DEFAULT_TZ

        with conn.transaction():
            conn.execute("UPDATE media SET status = 'processing', error = NULL WHERE id = %s", (media_id,))
            _publish_media(conn, media_id=media_id, concert_id=concert_id_s, fan_id=fan_id_s,
                           status="processing", error=None)

        sha256: str | None = None
        size_bytes: int | None = None
        try:
            tour_id, stage_start_utc, data_label, performed = _load_timeline(conn, concert_id_s, tz)

            with tempfile.TemporaryDirectory() as tmp:
                tmp_dir = Path(tmp)
                suffix = Path(orig_name or storage_key).suffix or ".bin"
                raw_path = tmp_dir / f"raw{suffix}"
                mc.fget_object("raw", storage_key, str(raw_path))
                sha256, size_bytes = _sha256_and_size(raw_path)

                res = preprocess_file(raw_path, tmp_dir / "derived", concert_tz=tz, source=source)

                proxy_key: str | None = None
                if res.proxy_path and res.proxy_derived_name:
                    proxy_key = keys.media_derived_key(concert_id_s, media_id, res.proxy_derived_name)
                    ctype = "video/mp4" if res.proxy_derived_name.endswith(".mp4") else "image/jpeg"
                    mc.fput_object("derived", proxy_key, str(res.proxy_path), content_type=ctype)

                audio_key: str | None = None
                if res.audio_path:
                    audio_key = keys.media_derived_key(concert_id_s, media_id, "audio.wav")
                    mc.fput_object("derived", audio_key, str(res.audio_path), content_type="audio/wav")

                thumbs_prefix: str | None = None
                if res.thumb_paths:
                    thumbs_prefix = keys.media_thumbs_prefix(concert_id_s, media_id)
                    for idx, thumb_path in enumerate(res.thumb_paths):
                        t_key = keys.media_thumb_key(concert_id_s, media_id, idx)
                        mc.fput_object("derived", t_key, str(thumb_path), content_type="image/jpeg")

                outcome = _place_media(
                    res, mc=mc, tour_id=tour_id, stage_start_utc=stage_start_utc,
                    performed=performed, tmp_dir=tmp_dir,
                )

                # every processed file gets 2 s window signals: the aftermovie uses unplaced media too (it runs on its
                # own soundtrack, so the concert moment does not matter); reactions still count placed media only
                raw_windows: list = []
                sections: list = []
                signals_error: str | None = None
                if outcome.status in ("placed", "unplaced"):
                    try:
                        raw_windows, sections = windows.analyze(res, raw_path, outcome, mc=mc, conn=conn,
                                                                tmp_dir=tmp_dir)
                    except Exception as exc:  # placement stays valid; the reason is kept in meta
                        signals_error = f"{type(exc).__name__}: {exc}"
                        log.exception("signals_failed media=%s", media_id)

            meta = dict(res.meta)
            if signals_error:
                meta["signals_error"] = signals_error
            if outcome.has_usable_audio is False:
                meta["has_audio"] = False

            with conn.transaction():
                conn.execute(
                    """UPDATE media
                          SET type = %s,
                              mime = %s,
                              sha256 = %s,
                              size_bytes = %s,
                              proxy_key = %s,
                              audio_key = %s,
                              thumbs_prefix = %s,
                              captured_at = %s,
                              captured_at_source = %s,
                              device_model = %s,
                              duration_s = %s,
                              width = %s,
                              height = %s,
                              fps = %s,
                              rotation = %s,
                              meta = %s,
                              status = %s,
                              error = %s,
                              song_id = %s,
                              offset_in_song_s = %s,
                              concert_offset_s = %s,
                              sync_method = %s,
                              sync_confidence = %s
                        WHERE id = %s""",
                    (
                        res.media_type,
                        res.mime,
                        sha256,
                        size_bytes,
                        proxy_key,
                        audio_key,
                        thumbs_prefix,
                        res.captured_at,
                        res.captured_at_source,
                        res.device_model,
                        res.duration_s,
                        res.width,
                        res.height,
                        res.fps,
                        res.rotation,
                        Jsonb(meta),
                        outcome.status,
                        outcome.error,
                        outcome.song_id,
                        outcome.offset_in_song_s,
                        outcome.concert_offset_s,
                        outcome.sync_method,
                        outcome.sync_confidence,
                        media_id,
                    ),
                )
                if raw_windows:
                    windows.store(conn, media_id=media_id, concert_id=concert_id_s, outcome=outcome,
                                  raws=raw_windows, sections=sections)
                    windows.renormalize_concert(conn, concert_id_s)
                if outcome.status == "placed" and data_label == "real":
                    already_queued = conn.execute(
                        """SELECT 1 FROM jobs
                            WHERE concert_id = %s AND kind = 'recompute_reactions' AND status = 'queued'
                            LIMIT 1""",
                        (concert_id_s,),
                    ).fetchone()
                    if already_queued is None:
                        jobs.enqueue(conn, "recompute_reactions", {}, concert_id=concert_id_s)

                _publish_media(
                    conn, media_id=media_id, concert_id=concert_id_s, fan_id=fan_id_s,
                    status=outcome.status, error=outcome.error,
                    song_id=outcome.song_id,
                    offset_in_song_s=outcome.offset_in_song_s,
                    concert_offset_s=outcome.concert_offset_s,
                    sync_method=outcome.sync_method,
                    sync_confidence=outcome.sync_confidence,
                )
        except MediaValidationError as exc:
            # 10 §11: validation errors fail immediately with no job retry
            _mark_failed(conn, media_id=media_id, concert_id=concert_id_s, fan_id=fan_id_s,
                         error=exc.code, sha256=sha256, size_bytes=size_bytes)
            return
        except Exception as exc:
            if job.attempts >= jobs.MAX_ATTEMPTS:
                _mark_failed(conn, media_id=media_id, concert_id=concert_id_s, fan_id=fan_id_s,
                             error=f"{type(exc).__name__}: {exc}", sha256=sha256, size_bytes=size_bytes)
            raise

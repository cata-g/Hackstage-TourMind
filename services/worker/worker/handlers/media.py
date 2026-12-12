"""Job `ingest_media` (10 §7, §11; #20): pre-processes an uploaded raw file and publishes SSE media status updates."""
from __future__ import annotations

import hashlib
import os
import tempfile
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb
from tourmind_common import events, jobs, keys
from tourmind_common.clock import DEFAULT_TZ
from tourmind_common.jobs import Job, register
from tourmind_common.storage import client_from_env

from worker.memory.preprocess import MediaValidationError, preprocess_file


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
                              meta = %s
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
                        Jsonb(res.meta),
                        media_id,
                    ),
                )
                _publish_media(
                    conn, media_id=media_id, concert_id=concert_id_s, fan_id=fan_id_s,
                    status="processing", error=None, stage="preprocessed",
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

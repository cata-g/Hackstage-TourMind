"""Presigned uploads and concert upload settings (PRD 10 §6, #19).

The file goes from the phone straight into MinIO (`raw`), never through the API. `presign` reserves the media row
so the limits (files and bytes per fan) hold even when many URLs are requested before any upload finishes;
`complete` checks the object is really in MinIO and queues `ingest_media` once.
"""
from __future__ import annotations

import posixpath
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Literal
from uuid import UUID

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Request
from minio.error import S3Error
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool
from tourmind_common import jobs

from app import storage
from app.db import get_conn
from app.deps.fan import FAN_COOKIE, FAN_HEADER, Fan, fan_by_token
from app.deps.permissions import SESSION_COOKIE, Access, concert_access, decode_session, require_role

router = APIRouter(tags=["media"])

MB, GB = 1024 * 1024, 1024 * 1024 * 1024
VIDEO_EXT = {".mp4", ".mov"}
PHOTO_EXT = {".jpg", ".jpeg", ".heic", ".png"}
# 10 §6: a fan uploads up to 10 files, 500 MB each and 2 GB in total; photographers and the team 200 files, 4 GB each
LIMITS = {"fan": {"files": 10, "file_bytes": 500 * MB, "total_bytes": 2 * GB},
          "pro": {"files": 200, "file_bytes": 4 * GB, "total_bytes": None},
          "team": {"files": 200, "file_bytes": 4 * GB, "total_bytes": None}}
PENDING = "upload_pending"  # media.meta key while the URL is issued but the upload is not confirmed


class PresignIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    concert_id: UUID
    filename: str = Field(min_length=1, max_length=255)
    mime: str = Field(min_length=1, max_length=100)
    size: int = Field(gt=0)


@dataclass(frozen=True)
class Uploader:
    source: Literal["fan", "pro", "team"]
    consent_promo: bool
    fan: Fan | None = None
    user_id: UUID | None = None


def _as_fan(fan: Fan, concert_id: UUID) -> Uploader:
    if fan.concert_id != concert_id:
        raise HTTPException(403, "sesiunea ta e pentru alt concert")
    return Uploader("fan", fan.consent_promo, fan=fan)


async def _member(request: Request, conn: psycopg.AsyncConnection, concert_id: UUID) -> Uploader | None:
    """A logged-in member who may upload: photographer -> pro, tour manager -> team (01 §4)."""
    parsed = decode_session(request.cookies.get(SESSION_COOKIE), request.app.state.settings)
    if parsed is None:
        return None  # no (valid) member session: the caller may still be a fan
    user_id = parsed[0]
    access = await concert_access(conn, concert_id, user_id, {"photographer", "tour_manager"})
    return Uploader("pro" if access.role == "photographer" else "team", True, user_id=user_id)


async def identify(request: Request, conn: psycopg.AsyncConnection, concert_id: UUID) -> Uploader:
    """Who is uploading: an explicit fan token, else a member session, else the fan cookie. Anyone else: 403."""
    header = request.headers.get(FAN_HEADER)
    if header:
        fan = await fan_by_token(conn, header)
        if fan is None:
            raise HTTPException(403, "sesiune invalidă")
        return _as_fan(fan, concert_id)
    member = await _member(request, conn, concert_id)
    if member is not None:
        return member
    fan = await fan_by_token(conn, request.cookies.get(FAN_COOKIE))
    if fan is None:
        raise HTTPException(403, "ai nevoie de o sesiune: acceptă consimțământul sau autentifică-te")
    return _as_fan(fan, concert_id)


def _kind(filename: str) -> tuple[str, Literal["video", "photo"]]:
    ext = posixpath.splitext(filename)[1].lower()
    if ext in VIDEO_EXT:
        return ext, "video"
    if ext in PHOTO_EXT:
        return ext, "photo"
    raise HTTPException(415, "formatul nu e acceptat: video .mp4 sau .mov, poze .jpg, .jpeg, .heic sau .png")


async def _usage(conn: psycopg.AsyncConnection, who: Uploader, concert_id: UUID) -> tuple[int, int]:
    """Files and bytes already used by this uploader: confirmed uploads and URLs still valid (15 minutes)."""
    where, args = (("fan_id = %s", (who.fan.id,)) if who.fan
                   else ("user_id = %s AND concert_id = %s", (who.user_id, concert_id)))
    cur = await conn.execute(
        f"SELECT count(*), coalesce(sum(size_bytes), 0) FROM media WHERE {where}"
        f" AND (NOT coalesce(meta ? %s, false) OR created_at > now() - interval '15 minutes')", (*args, PENDING))
    count, total = await cur.fetchone()
    return count, int(total)


@router.post("/uploads/presign")
async def presign(body: PresignIn, request: Request, conn: psycopg.AsyncConnection = Depends(get_conn)) -> dict:
    """`{media_id, put_url, expires_at}`; checks the session, `uploads_open` and the limits of 10 §6 (TMI-03, TMI-04)."""
    who = await identify(request, conn, body.concert_id)
    cur = await conn.execute("SELECT uploads_open FROM concerts WHERE id = %s", (body.concert_id,))
    row = await cur.fetchone()
    if row is None:
        raise HTTPException(404, "nu există")
    if not row[0]:
        raise HTTPException(403, "încărcarea e închisă pentru acest concert")
    ext, media_type = _kind(body.filename)
    limits = LIMITS[who.source]
    if body.size > limits["file_bytes"]:
        raise HTTPException(413, f"fișierul depășește limita de {limits['file_bytes'] // MB} MB")
    async with conn.transaction():
        if who.fan:  # serialises concurrent presigns of the same fan, so the limits cannot be raced
            await conn.execute("SELECT 1 FROM fans WHERE id = %s FOR UPDATE", (who.fan.id,))
        files, used = await _usage(conn, who, body.concert_id)
        if files >= limits["files"]:
            raise HTTPException(409, f"ai atins limita de {limits['files']} fișiere")
        if limits["total_bytes"] is not None and used + body.size > limits["total_bytes"]:
            raise HTTPException(413, f"ai depăși limita totală de {limits['total_bytes'] // GB} GB")
        media_id = uuid.uuid4()
        key = storage.media_raw_key(body.concert_id, media_id, ext)
        await conn.execute(
            "INSERT INTO media (id, concert_id, fan_id, user_id, source, type, storage_key, sha256, mime, size_bytes,"
            " original_filename, status, consent_promo, meta)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s, '', %s, %s, %s, 'uploaded', %s, %s)",
            (media_id, body.concert_id, who.fan.id if who.fan else None, who.user_id, who.source, media_type, key,
             body.mime, body.size, body.filename, who.consent_promo, Jsonb({PENDING: True})))
    settings = request.app.state.settings
    put_url = await run_in_threadpool(storage.presign_put, "raw", key, None, settings)
    expires_at = datetime.now(timezone.utc) + timedelta(seconds=settings.presign_ttl_seconds)
    return {"media_id": str(media_id), "put_url": put_url, "expires_at": expires_at.isoformat()}


@router.post("/media/{media_id}/complete", status_code=202)
async def complete(media_id: UUID, request: Request, conn: psycopg.AsyncConnection = Depends(get_conn)) -> dict:
    """Confirms the upload and starts `ingest_media` (once, however many times it is called)."""
    cur = await conn.execute("SELECT concert_id, fan_id, user_id, storage_key, meta ? %s FROM media WHERE id = %s",
                             (PENDING, media_id))
    row = await cur.fetchone()
    if row is None:
        raise HTTPException(404, "nu există")
    concert_id, fan_id, user_id, key, pending = row
    who = await identify(request, conn, concert_id)
    if (who.fan and who.fan.id != fan_id) or (not who.fan and who.user_id != user_id):
        raise HTTPException(404, "nu există")  # someone else's media: never confirmed to exist
    if not pending:
        cur = await conn.execute(
            "SELECT id FROM jobs WHERE kind = 'ingest_media' AND payload ->> 'media_id' = %s ORDER BY created_at LIMIT 1",
            (str(media_id),))
        job = await cur.fetchone()
        return {"job_id": str(job[0]) if job else None, "already_completed": True}
    try:
        stat = await run_in_threadpool(storage.internal_client(request.app.state.settings).stat_object, "raw", key)
    except S3Error as exc:
        if exc.code in ("NoSuchKey", "NoSuchBucket"):
            raise HTTPException(409, "fișierul nu a ajuns încă în stocare: termină încărcarea și încearcă din nou")
        raise
    if stat.size > LIMITS[who.source]["file_bytes"]:
        raise HTTPException(413, "fișierul încărcat depășește limita")
    async with conn.transaction():
        cur = await conn.execute(
            "UPDATE media SET meta = meta - %s, size_bytes = %s WHERE id = %s AND meta ? %s RETURNING id",
            (PENDING, stat.size, media_id, PENDING))
        if await cur.fetchone() is None:  # a parallel complete won the race
            return {"job_id": None, "already_completed": True}
        job_id = await jobs.aenqueue(conn, "ingest_media", {"media_id": str(media_id)}, concert_id=concert_id)
    return {"job_id": job_id, "already_completed": False}


class ConcertPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    uploads_open: bool | None = None
    status: Literal["planned", "today", "done"] | None = None


@router.patch("/concerts/{concert_id}")
async def patch_concert(concert_id: UUID, body: ConcertPatch, conn: psycopg.AsyncConnection = Depends(get_conn),
                        _access: Access = Depends(require_role("tour_manager"))) -> dict:
    """Opens or closes uploads and marks the concert as finished (10 §13; `done` lets Show Report be generated)."""
    changes = body.model_dump(exclude_none=True)
    if not changes:
        raise HTTPException(422, "trimite uploads_open sau status")
    sets = ", ".join(f"{col} = %s" for col in changes)
    cur = await conn.execute(f"UPDATE concerts SET {sets} WHERE id = %s RETURNING uploads_open, status",
                             (*changes.values(), concert_id))
    row = await cur.fetchone()
    return {"concert_id": str(concert_id), "uploads_open": row[0], "status": row[1]}

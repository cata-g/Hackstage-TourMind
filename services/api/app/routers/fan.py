"""Fan sessions, consent, personal link, deletion (PRD 01 §3, §5, §10, #16)."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

import psycopg
from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator
from starlette.concurrency import run_in_threadpool

from .. import storage
from ..db import get_conn
from ..deps.fan import FAN_COOKIE, FAN_COOKIE_MAX_AGE, Fan, hash_token, new_token, not_found, require_fan

router = APIRouter(tags=["fan"])

PERSONAL_KINDS = ("personal_clip", "poster")


class FanSessionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    concert_code: str = Field(min_length=1, max_length=100)
    # without the mandatory consent no session and no upload URL exist (01 §5): 422
    consent_processing: Literal[True]
    consent_promo: bool = False
    consent_version: str = Field(min_length=1, max_length=50)
    email: str | None = Field(default=None, max_length=320)

    @field_validator("email")
    @classmethod
    def _email(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        value = value.strip().lower()
        if "@" not in value.strip("@"):
            raise ValueError("email invalid")
        return value


def _set_fan_cookie(response: Response, token: str, secure: bool) -> None:
    response.set_cookie(FAN_COOKIE, token, max_age=FAN_COOKIE_MAX_AGE, path="/",
                        httponly=True, secure=secure, samesite="lax")


@router.post("/fan/sessions", status_code=201)
async def create_fan_session(body: FanSessionIn, request: Request, response: Response,
                             conn: psycopg.AsyncConnection = Depends(get_conn)) -> dict:
    """QR → consent → personal token (32 random bytes; only its SHA-256 is stored)."""
    settings = request.app.state.settings
    cur = await conn.execute("SELECT id FROM concerts WHERE code = %s", (body.concert_code,))
    row = await cur.fetchone()
    if row is None:
        raise not_found()
    token = new_token()
    now = datetime.now(timezone.utc)
    await conn.execute(
        "INSERT INTO fans (concert_id, token_hash, email, consent_processing_at, consent_promo, consent_promo_at,"
        " consent_version) VALUES (%s, %s, %s, %s, %s, %s, %s)",
        (row[0], hash_token(token), body.email, now, body.consent_promo, now if body.consent_promo else None,
         body.consent_version),
    )
    _set_fan_cookie(response, token, getattr(settings, "cookie_secure", True))
    return {"fan_token": token, "fan_url": f"{settings.public_web_url.rstrip('/')}/f/{token}",
            "concert_id": str(row[0]), "consent_promo": body.consent_promo}


def _presign(bucket: str, key: str | None, settings) -> str | None:
    return storage.presign_get(bucket, key, settings=settings) if key else None


@router.get("/fan/{fan_token}")
async def get_fan(fan_token: str, request: Request, fan: Fan = Depends(require_fan),
                  conn: psycopg.AsyncConnection = Depends(get_conn)) -> dict:
    """The fan's own files, statuses and personal results; never another fan's."""
    settings = request.app.state.settings
    ccur = await conn.execute(
        "SELECT c.code, c.date, c.uploads_open, v.city, v.name, t.name, t.artist_name"
        " FROM concerts c JOIN venues v ON v.id = c.venue_id JOIN tours t ON t.id = c.tour_id WHERE c.id = %s",
        (fan.concert_id,))
    code, cdate, uploads_open, city, venue, tour, artist = await ccur.fetchone()
    mcur = await conn.execute(
        "SELECT id, type, status, error, original_filename, song_id, concert_offset_s, created_at"
        " FROM media WHERE fan_id = %s AND NOT coalesce(meta ? 'upload_pending', false) ORDER BY created_at", (fan.id,))
    media = [{"id": str(r[0]), "type": r[1], "status": r[2], "error": r[3], "original_filename": r[4],
              "song_id": str(r[5]) if r[5] else None,
              "concert_offset_s": float(r[6]) if r[6] is not None else None, "created_at": r[7].isoformat()}
             for r in await mcur.fetchall()]
    rcur = await conn.execute(
        "SELECT id, kind, status, storage_key, thumbnail_key, duration_s, error FROM renders"
        " WHERE fan_id = %s AND kind = ANY(%s) ORDER BY created_at", (fan.id, list(PERSONAL_KINDS)))
    renders = []
    for rid, kind, status, key, thumb, duration, error in await rcur.fetchall():
        ready = status in ("ready", "approved")
        renders.append({
            "id": str(rid), "kind": kind, "status": status, "error": error,
            "duration_s": float(duration) if duration is not None else None,
            "url": await run_in_threadpool(_presign, "renders", key, settings) if ready else None,
            "thumbnail_url": await run_in_threadpool(_presign, "renders", thumb, settings) if ready else None,
        })
    return {
        "fan_id": str(fan.id), "consent_promo": fan.consent_promo, "consent_version": fan.consent_version,
        "concert": {"id": str(fan.concert_id), "code": code, "date": cdate.isoformat(), "uploads_open": uploads_open,
                    "city": city, "venue": venue, "tour": tour, "artist": artist},
        "media": media, "renders": renders,
    }


def _remove_objects(settings, objects: dict[str, set[str]], prefixes: dict[str, set[str]]) -> None:
    client = storage.internal_client(settings)
    for bucket, pfxs in prefixes.items():
        for prefix in pfxs:
            for obj in client.list_objects(bucket, prefix=prefix, recursive=True):
                objects.setdefault(bucket, set()).add(obj.object_name)
    for bucket, keys in objects.items():
        for key in keys:
            client.remove_object(bucket, key)


@router.delete("/fan/{fan_token}", status_code=204)
async def delete_fan(fan_token: str, request: Request, fan: Fan = Depends(require_fan),
                     conn: psycopg.AsyncConnection = Depends(get_conn)) -> Response:
    """„Șterge materialele mele” (01 §5): rows, MinIO objects and personal renders; official renders that used
    the fan's media get `needs_rerender` (ROL-15)."""
    settings = request.app.state.settings
    mcur = await conn.execute(
        "SELECT id, concert_id, storage_key, proxy_key, audio_key, thumbs_prefix, embeddings_key"
        " FROM media WHERE fan_id = %s", (fan.id,))
    media_rows = await mcur.fetchall()
    rcur = await conn.execute("SELECT storage_key, thumbnail_key FROM renders WHERE fan_id = %s", (fan.id,))
    render_rows = await rcur.fetchall()

    objects: dict[str, set[str]] = {"raw": set(), "derived": set(), "renders": set()}
    prefixes: dict[str, set[str]] = {"raw": set(), "derived": set()}
    media_ids = []
    for mid, cid, raw_key, proxy, audio, thumbs, emb in media_rows:
        media_ids.append(str(mid))
        if raw_key:
            objects["raw"].add(raw_key)
        objects["derived"].update(k for k in (proxy, audio, emb) if k)
        # every derived file of a media item lives under concerts/{concert}/media/{media}/ (02 §4)
        base = f"concerts/{cid}/media/{mid}"
        prefixes["raw"].add(base)
        prefixes["derived"].add(base + "/")
        if thumbs:
            prefixes["derived"].add(thumbs)
    for key, thumb in render_rows:
        objects["renders"].update(k for k in (key, thumb) if k)

    async with conn.transaction():
        if media_ids:
            # official renders whose EDL used the fan's media must be regenerated without it
            await conn.execute(
                "UPDATE renders r SET status = 'needs_rerender' FROM edl e"
                " WHERE r.edl_id = e.id AND e.mode = 'tour' AND r.status = 'approved'"
                " AND EXISTS (SELECT 1 FROM unnest(%s::text[]) m WHERE e.json::text LIKE '%%' || m || '%%')",
                (media_ids,))
        # media, media_windows, personal edl and renders cascade from fans
        await conn.execute("DELETE FROM fans WHERE id = %s", (fan.id,))

    await run_in_threadpool(_remove_objects, settings, objects, prefixes)
    response = Response(status_code=204)
    response.delete_cookie(FAN_COOKIE, path="/", httponly=True,
                           secure=getattr(settings, "cookie_secure", True), samesite="lax")
    return response

"""Dev page to try Tour Memory end to end on localhost (`/dev`). Mounted only with DEV_TOOLS=1.

It only creates the setup the seed (#14) does not have yet (a tour, a concert, the song and a tour manager session);
every other step of the page calls the real API: reference upload, presigned uploads, POST /outputs.
"""
from __future__ import annotations

import uuid
from datetime import date
from pathlib import Path
from uuid import UUID

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from app import storage
from app.db import get_conn
from app.deps.permissions import Access, hash_password, require_role, set_session_cookie

router = APIRouter(tags=["dev"])
PAGE = Path(__file__).resolve().parent.parent / "static" / "dev.html"


class DevSetupIn(BaseModel):
    title: str = Field(default="Piesa de test", min_length=1, max_length=120)
    duration_s: float = Field(gt=0, le=3600)


@router.get("/dev", response_class=HTMLResponse, include_in_schema=False)
async def dev_page() -> HTMLResponse:
    return HTMLResponse(PAGE.read_text(encoding="utf-8"))


@router.post("/dev/setup", include_in_schema=False)
async def dev_setup(body: DevSetupIn, request: Request, response: Response,
                    conn: psycopg.AsyncConnection = Depends(get_conn)) -> dict:
    """A fresh tour + concert + song, and a tour manager session on it (cookie)."""
    async with conn.transaction():
        tour = (await (await conn.execute(
            "INSERT INTO tours (name, artist_name) VALUES ('Dev', 'Artist') RETURNING id")).fetchone())[0]
        venue = (await (await conn.execute(
            "INSERT INTO venues (name, city, capacity_total, data_label) VALUES ('Sala dev', 'București', 500, 'real')"
            " RETURNING id")).fetchone())[0]
        concert = (await (await conn.execute(
            "INSERT INTO concerts (tour_id, venue_id, code, date, stage_time_local, status, uploads_open, data_label)"
            " VALUES (%s, %s, %s, %s, '20:00', 'done', true, 'real') RETURNING id",
            (tour, venue, f"dev-{uuid.uuid4().hex[:6]}", date.today()))).fetchone())[0]
        song = (await (await conn.execute(
            "INSERT INTO songs (tour_id, ref, title, duration_s, tempo) VALUES (%s, 'song', %s, %s, 'up') RETURNING id",
            (tour, body.title, body.duration_s))).fetchone())[0]
        await conn.execute("UPDATE tours SET aftermovie_song_id = %s WHERE id = %s", (song, tour))
        await conn.execute("INSERT INTO setlist (concert_id, position, song_id, is_encore) VALUES (%s, 1, %s, false)",
                           (concert, song))
        user = (await (await conn.execute(
            "INSERT INTO users (email, name, password_hash) VALUES (%s, 'Dev TM', %s) RETURNING id",
            (f"tm-{uuid.uuid4().hex[:8]}@tourmind.dev", hash_password(uuid.uuid4().hex)))).fetchone())[0]
        await conn.execute("INSERT INTO tour_members (tour_id, user_id, role) VALUES (%s, %s, 'tour_manager')",
                           (tour, user))
    settings = request.app.state.settings
    set_session_cookie(response, user, settings)
    return {"tour_id": str(tour), "concert_id": str(concert), "song_id": str(song)}


@router.get("/dev/concerts/{concert_id}/status", include_in_schema=False)
async def dev_status(concert_id: UUID, request: Request, conn: psycopg.AsyncConnection = Depends(get_conn),
                     _access: Access = Depends(require_role("tour_manager"))) -> dict:
    """Song analysis, every file with its status, and the renders with a playable URL."""
    settings = request.app.state.settings
    cur = await conn.execute(
        "SELECT s.analysis_key IS NOT NULL, s.bpm FROM concerts c JOIN tours t ON t.id = c.tour_id"
        " JOIN songs s ON s.id = t.aftermovie_song_id WHERE c.id = %s", (concert_id,))
    row = await cur.fetchone()
    if row is None:
        raise HTTPException(404, "nu există")
    cur = await conn.execute(
        "SELECT original_filename, type, status, error, sync_method, sync_confidence, concert_offset_s,"
        " (SELECT count(*) FROM media_windows w WHERE w.media_id = m.id)"
        " FROM media m WHERE concert_id = %s AND NOT coalesce(meta ? 'upload_pending', false) ORDER BY created_at",
        (concert_id,))
    media = [{"name": r[0], "type": r[1], "status": r[2], "error": r[3], "sync_method": r[4],
              "sync_confidence": r[5], "concert_offset_s": float(r[6]) if r[6] is not None else None,
              "windows": r[7]} for r in await cur.fetchall()]
    cur = await conn.execute(
        "SELECT r.id, r.kind, r.status, r.error, r.storage_key, r.duration_s, r.width, r.height, e.fallback_used"
        " FROM renders r LEFT JOIN edl e ON e.id = r.edl_id WHERE r.concert_id = %s ORDER BY r.created_at DESC",
        (concert_id,))
    renders = []
    for rid, kind, status, error, key, dur, w, h, fallback in await cur.fetchall():
        url = await run_in_threadpool(storage.presign_get, "renders", key, None, settings) if key else None
        renders.append({"id": str(rid), "kind": kind, "status": status, "error": error, "url": url,
                        "duration_s": float(dur) if dur is not None else None, "width": w, "height": h,
                        "rule_based": fallback})
    return {"song_analysed": row[0], "bpm": float(row[1]) if row[1] is not None else None,
            "media": media, "renders": renders}

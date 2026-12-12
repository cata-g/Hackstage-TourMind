"""Show Report (PRD 20 §8, #32): start the generation, read the newest report, the clips of a moment."""
from uuid import UUID

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from tourmind_common.jobs import aenqueue

from app import storage
from app.db import get_conn
from app.deps.permissions import Access, require_role

router = APIRouter(tags=["reports"])

NOT_DONE = "Raportul se poate genera după ce concertul s-a încheiat"
DEMO_NO_CLIPS = "Datele demonstrative nu au clipuri"
NO_CLIPS = "Niciun clip din acest moment"


async def _concert(conn: psycopg.AsyncConnection, concert_id: UUID) -> tuple[str, str]:
    cur = await conn.execute("SELECT status, data_label FROM concerts WHERE id = %s", (concert_id,))
    return await cur.fetchone()  # the role dependency already answered 404 for an unknown concert


@router.post("/concerts/{concert_id}/report", status_code=202)
async def generate_report(concert_id: UUID, conn: psycopg.AsyncConnection = Depends(get_conn),
                          _access: Access = Depends(require_role("tour_manager"))):
    """Starts `report_generate` (20 §5). Only once the concert is over (`status = 'done'`, 20 §11)."""
    status, _label = await _concert(conn, concert_id)
    if status != "done":
        raise HTTPException(409, detail=NOT_DONE)
    job_id = await aenqueue(conn, "report_generate", {"concert_id": str(concert_id)}, concert_id=concert_id)
    return {"job_id": str(job_id), "concert_id": str(concert_id)}


@router.get("/concerts/{concert_id}/report")
async def get_report(concert_id: UUID, conn: psycopg.AsyncConnection = Depends(get_conn),
                     access: Access = Depends(require_role("tour_manager", "artist", "label"))):
    """The newest report (JSON + summary) and the energy curve; `report` is null until one is generated.

    The curve comes from `reaction_timeline` as it is: generating a report never recomputes a demonstrative curve."""
    status, data_label = await _concert(conn, concert_id)
    cur = await conn.execute(
        "SELECT id, json, summary_text, model, created_at FROM show_reports WHERE concert_id = %s"
        " ORDER BY created_at DESC, id DESC LIMIT 1", (concert_id,))
    row = await cur.fetchone()
    cur = await conn.execute(
        "SELECT t, song_id, reaction, n_sources, confidence FROM reaction_timeline WHERE concert_id = %s ORDER BY t",
        (concert_id,))
    timeline = [{"t": float(t), "song_id": None if sid is None else str(sid),
                 "reaction": None if reaction is None else round(float(reaction), 3), "n_sources": n,
                 "confidence": confidence} for t, sid, reaction, n, confidence in await cur.fetchall()]
    report = None
    if row:
        rid, data, summary, model, created_at = row
        report = {"id": str(rid), "created_at": created_at.isoformat(), "model": model, "summary_text": summary,
                  "data": data}
    return {"concert_id": str(concert_id), "status": status, "data_label": data_label,
            "can_generate": access.role == "tour_manager" and status == "done",
            "report": report, "timeline": timeline}


@router.get("/concerts/{concert_id}/moments")
async def moment_clips(concert_id: UUID, request: Request, t: float = Query(..., ge=0),
                       conn: psycopg.AsyncConnection = Depends(get_conn),
                       access: Access = Depends(require_role("tour_manager", "artist"))):
    """The clips playing at concert second `t`, each with the offset to start it at (20 §4.2).

    The tour manager gets every clip; the artist only those with the optional consent (01 §5), filtered in SQL.
    The label gets none (403 from the role check). Hidden media are left out (01 §7)."""
    _status, data_label = await _concert(conn, concert_id)
    where = ["concert_id = %(c)s", "type = 'video'", "status = 'placed'", "NOT hidden",
             "concert_offset_s <= %(t)s", "concert_offset_s + duration_s > %(t)s"]
    if access.role == "artist":
        where.append("consent_promo")
    cur = await conn.execute(
        f"""SELECT id, source, concert_offset_s, duration_s, sync_confidence, proxy_key FROM media
            WHERE {' AND '.join(where)} ORDER BY sync_confidence DESC NULLS LAST, id""", {"c": concert_id, "t": t})
    settings = request.app.state.settings
    clips = [{"media_id": str(mid), "source": source, "start_s": round(t - float(offset), 3),
              "duration_s": float(duration), "sync_confidence": None if conf is None else float(conf),
              "url": storage.presign_get("derived", proxy, settings=settings) if proxy else None}
             for mid, source, offset, duration, conf, proxy in await cur.fetchall()]
    message = DEMO_NO_CLIPS if data_label == "demonstrativ" and not clips else (None if clips else NO_CLIPS)
    return {"concert_id": str(concert_id), "t": t, "data_label": data_label, "clips": clips, "message": message}

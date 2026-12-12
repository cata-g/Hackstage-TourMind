"""Rider Auditor (PRD 21 §7, #35-#37): the tour rider and its extraction (#35)."""
import asyncio
import io
import uuid
from uuid import UUID

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from tourmind_common.jobs import aenqueue

from app import storage
from app.db import get_conn
from app.deps.permissions import Access, CurrentUser, require_role, tour_access

router = APIRouter(tags=["rider"])

READERS = frozenset({"tour_manager", "artist", "crew"})  # 21 §2, 01 §4: the label does not see the rider
MAX_PDF_BYTES = 25 * 1024 * 1024
NOT_PDF = "Rider-ul trebuie să fie un fișier PDF."
TOO_BIG = "PDF-ul depășește 25 MB."
# 21 §4: listed, but without a check (foh and lighting until RID-13)
NOT_CHECKED = frozenset({"hospitality", "other", "foh", "lighting"})
ERROR_MESSAGES = {
    "scanned_pdf": "Rider-ul pare scanat. Pentru moment funcționează doar PDF-uri generate din calculator.",
    "invalid_pdf": "Fișierul nu poate fi citit ca PDF.",
}


async def rider_tour(conn: psycopg.AsyncConnection, rider_id: UUID) -> UUID:
    cur = await conn.execute("SELECT tour_id FROM riders WHERE id = %s", (rider_id,))
    row = await cur.fetchone()
    if row is None:
        raise HTTPException(404, detail="nu există")
    return row[0]


@router.post("/tours/{tour_id}/riders", status_code=202)
async def upload_rider(tour_id: UUID, request: Request, filename: str = Query("rider.pdf", max_length=200),
                       conn: psycopg.AsyncConnection = Depends(get_conn),
                       _access: Access = Depends(require_role("tour_manager"))) -> dict:
    """The rider PDF as the request body (`Content-Type: application/pdf`): stores the document, creates the next
    version of the tour rider and starts `rider_extract` (21 §5.1). Older versions stay in the history (21 §10)."""
    data = await request.body()
    if len(data) > MAX_PDF_BYTES:
        raise HTTPException(413, detail=TOO_BIG)
    if not data.startswith(b"%PDF"):
        raise HTTPException(422, detail=NOT_PDF)
    document_id = uuid.uuid4()
    key = storage.document_key(tour_id, document_id, ".pdf")
    settings = request.app.state.settings
    await asyncio.to_thread(storage.internal_client(settings).put_object, "documents", key, io.BytesIO(data), len(data),
                            content_type="application/pdf")
    async with conn.transaction():
        cur = await conn.execute(
            "SELECT r.version, r.document_id FROM riders r WHERE r.tour_id = %s ORDER BY r.version DESC LIMIT 1",
            (tour_id,))
        previous = await cur.fetchone()
        version = (previous[0] if previous else 0) + 1
        await conn.execute(
            "INSERT INTO documents (id, tour_id, kind, title, storage_key, mime, visibility, version)"
            " VALUES (%s, %s, 'rider', %s, %s, 'application/pdf', 'team', %s)",
            (document_id, tour_id, filename, key, version))
        if previous:
            await conn.execute("UPDATE documents SET superseded_by = %s WHERE id = %s", (document_id, previous[1]))
        cur = await conn.execute("INSERT INTO riders (tour_id, document_id, version) VALUES (%s, %s, %s) RETURNING id",
                                 (tour_id, document_id, version))
        rider_id = (await cur.fetchone())[0]
        job_id = await aenqueue(conn, "rider_extract", {"rider_id": str(rider_id)})
    return {"rider_id": str(rider_id), "document_id": str(document_id), "version": version, "job_id": job_id}


@router.get("/tours/{tour_id}/riders")
async def list_riders(tour_id: UUID, conn: psycopg.AsyncConnection = Depends(get_conn),
                      _access: Access = Depends(require_role(*READERS))) -> dict:
    """Every version of the tour rider, newest first (the audit uses the newest, 21 §10)."""
    cur = await conn.execute(
        "SELECT r.id, r.version, r.status, r.error, r.created_at, d.title,"
        " (SELECT count(*) FROM rider_items i WHERE i.rider_id = r.id)"
        " FROM riders r JOIN documents d ON d.id = r.document_id WHERE r.tour_id = %s ORDER BY r.version DESC",
        (tour_id,))
    return {"tour_id": str(tour_id), "riders": [
        {"id": str(r[0]), "version": r[1], "status": r[2], "error": r[3], "created_at": r[4].isoformat(),
         "title": r[5], "requirements": r[6]} for r in await cur.fetchall()]}


@router.get("/riders/{rider_id}")
async def get_rider(rider_id: UUID, request: Request, conn: psycopg.AsyncConnection = Depends(get_conn),
                    user_id: UUID = CurrentUser) -> dict:
    """The extracted requirements, by category with their source page, and the extraction check (21 §8)."""
    tour_id = await rider_tour(conn, rider_id)
    await tour_access(conn, tour_id, user_id, READERS)
    cur = await conn.execute(
        "SELECT r.version, r.status, r.extraction, r.error, r.created_at, d.title, d.storage_key"
        " FROM riders r JOIN documents d ON d.id = r.document_id WHERE r.id = %s", (rider_id,))
    version, status, extraction, error, created_at, title, key = await cur.fetchone()
    cur = await conn.execute(
        "SELECT id, category, item, item_normalized, qty, channel, spec, brought_by_band, notes, source_page"
        " FROM rider_items WHERE rider_id = %s ORDER BY source_page NULLS LAST, created_at, id", (rider_id,))
    items = [{"id": str(r[0]), "category": r[1], "item": r[2], "item_normalized": r[3], "qty": r[4], "channel": r[5],
              "spec": r[6], "brought_by_band": r[7], "notes": r[8], "source_page": r[9],
              "checked": r[1] not in NOT_CHECKED} for r in await cur.fetchall()]
    message = (extraction or {}).get("message") or ERROR_MESSAGES.get(error or "")
    return {"id": str(rider_id), "tour_id": str(tour_id), "version": version, "status": status, "error": error,
            "message": message, "extraction": extraction, "created_at": created_at.isoformat(),
            "document": {"title": title, "url": storage.presign_get("documents", key, settings=request.app.state.settings)},
            "items": items}

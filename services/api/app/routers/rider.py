"""Rider Auditor (PRD 21 §7, #35-#37): the tour rider and its extraction (#35), the audits (#36), the email (#37)."""
import asyncio
import io
import uuid
from typing import Literal
from uuid import UUID

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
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
        " FROM rider_items WHERE rider_id = %s ORDER BY source_page NULLS LAST, category, item", (rider_id,))
    items = [{"id": str(r[0]), "category": r[1], "item": r[2], "item_normalized": r[3], "qty": r[4], "channel": r[5],
              "spec": r[6], "brought_by_band": r[7], "notes": r[8], "source_page": r[9],
              "checked": r[1] not in NOT_CHECKED} for r in await cur.fetchall()]
    message = (extraction or {}).get("message") or ERROR_MESSAGES.get(error or "")
    return {"id": str(rider_id), "tour_id": str(tour_id), "version": version, "status": status, "error": error,
            "message": message, "extraction": extraction, "created_at": created_at.isoformat(),
            "document": {"title": title, "url": storage.presign_get("documents", key, settings=request.app.state.settings)},
            "items": items}


# ------------------------------------------------------------------------------------------- audits (#36)
NO_RIDER = "Încarcă întâi rider-ul turneului."
RIDER_NOT_READY = "Rider-ul nu e extras încă (sau extragerea a eșuat)."
STATUS_ORDER = {"red": 0, "yellow": 1, "green": 2}


class AuditIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rider_id: UUID | None = None  # default: the newest extracted version of the tour rider
    venue_id: UUID | None = None  # default: the concert's venue (another one from Tour Planner, 24)


@router.post("/concerts/{concert_id}/rider-audits", status_code=202)
async def start_audit(concert_id: UUID, body: AuditIn | None = None, conn: psycopg.AsyncConnection = Depends(get_conn),
                      access: Access = Depends(require_role("tour_manager"))) -> dict:
    """Starts `rider_audit` (21 §5.2) for the concert: the rider against the venue's sheet."""
    body = body or AuditIn()
    if body.rider_id:
        cur = await conn.execute("SELECT id, status FROM riders WHERE id = %s AND tour_id = %s",
                                 (body.rider_id, access.tour_id))
    else:
        cur = await conn.execute("SELECT id, status FROM riders WHERE tour_id = %s AND status = 'done'"
                                 " ORDER BY version DESC LIMIT 1", (access.tour_id,))
    rider = await cur.fetchone()
    if rider is None:
        raise HTTPException(404 if body.rider_id else 409, detail="nu există" if body.rider_id else NO_RIDER)
    if rider[1] != "done":
        raise HTTPException(409, detail=RIDER_NOT_READY)
    venue_id = body.venue_id
    if venue_id is None:
        cur = await conn.execute("SELECT venue_id FROM concerts WHERE id = %s", (concert_id,))
        venue_id = (await cur.fetchone())[0]
    elif (await (await conn.execute("SELECT 1 FROM venues WHERE id = %s", (venue_id,))).fetchone()) is None:
        raise HTTPException(404, detail="nu există")
    job_id = await aenqueue(conn, "rider_audit", {"rider_id": str(rider[0]), "concert_id": str(concert_id),
                                                  "venue_id": str(venue_id), "requested_by": str(access.user_id)},
                            concert_id=concert_id)
    return {"job_id": job_id, "rider_id": str(rider[0]), "concert_id": str(concert_id), "venue_id": str(venue_id)}


@router.get("/concerts/{concert_id}/rider-audits")
async def list_audits(concert_id: UUID, conn: psycopg.AsyncConnection = Depends(get_conn),
                      _access: Access = Depends(require_role(*READERS))) -> dict:
    """The audits of the concert, newest first (the page opens the newest)."""
    cur = await conn.execute(
        "SELECT a.id, a.status, a.counts, a.error, a.created_at, r.version, v.name, v.city"
        " FROM rider_audits a JOIN riders r ON r.id = a.rider_id JOIN venues v ON v.id = a.venue_id"
        " WHERE a.concert_id = %s ORDER BY a.created_at DESC", (concert_id,))
    return {"concert_id": str(concert_id), "audits": [
        {"id": str(r[0]), "status": r[1], "counts": r[2], "error": r[3], "created_at": r[4].isoformat(),
         "rider_version": r[5], "venue": {"name": r[6], "city": r[7]}} for r in await cur.fetchall()]}


async def audit_tour(conn: psycopg.AsyncConnection, audit_id: UUID) -> UUID:
    cur = await conn.execute("SELECT c.tour_id FROM rider_audits a JOIN concerts c ON c.id = a.concert_id"
                             " WHERE a.id = %s", (audit_id,))
    row = await cur.fetchone()
    if row is None:
        raise HTTPException(404, detail="nu există")
    return row[0]


@router.get("/rider-audits/{audit_id}")
async def get_audit(audit_id: UUID, conn: psycopg.AsyncConnection = Depends(get_conn),
                    user_id: UUID = CurrentUser) -> dict:
    """The checks (red first), the totals, the stage plot and the email draft (21 §8)."""
    access = await tour_access(conn, await audit_tour(conn, audit_id), user_id, READERS)
    cur = await conn.execute(
        "SELECT a.status, a.counts, a.stage_plot, a.error, a.created_at, a.rider_id, r.version, a.concert_id, c.code,"
        " c.date, v.id, v.name, v.city"
        " FROM rider_audits a JOIN riders r ON r.id = a.rider_id JOIN concerts c ON c.id = a.concert_id"
        " JOIN venues v ON v.id = a.venue_id WHERE a.id = %s", (audit_id,))
    (status, counts, plot, error, created_at, rider_id, version, concert_id, code, day, venue_id, venue_name,
     city) = await cur.fetchone()
    cur = await conn.execute(
        "SELECT k.id, k.rider_item_id, k.requirement_label, k.status, k.venue_value, k.reason, k.resolved_at,"
        " k.resolved_note, i.category, i.item_normalized, i.qty, i.source_page, i.brought_by_band"
        " FROM rider_checks k LEFT JOIN rider_items i ON i.id = k.rider_item_id WHERE k.audit_id = %s"
        " ORDER BY i.source_page NULLS LAST, i.category, k.requirement_label", (audit_id,))
    checks = [{"id": str(r[0]), "rider_item_id": str(r[1]) if r[1] else None, "label": r[2], "status": r[3],
               "venue_value": r[4], "reason": r[5], "resolved_at": r[6].isoformat() if r[6] else None,
               "resolved_note": r[7], "category": r[8], "item_normalized": r[9], "qty": r[10], "source_page": r[11],
               "brought_by_band": r[12]} for r in await cur.fetchall()]
    checks.sort(key=lambda c: STATUS_ORDER[c["status"]])  # stable: page, category, label inside each colour
    cur = await conn.execute("SELECT id, to_email, subject, body, status FROM rider_emails WHERE audit_id = %s"
                             " ORDER BY created_at DESC LIMIT 1", (audit_id,))
    row = await cur.fetchone()
    email = None if row is None else {"id": str(row[0]), "to_email": row[1], "subject": row[2], "body": row[3],
                                      "status": row[4]}
    return {"id": str(audit_id), "status": status, "error": error, "counts": counts, "stage_plot": plot,
            "created_at": created_at.isoformat(), "rider": {"id": str(rider_id), "version": version},
            "concert": {"id": str(concert_id), "code": code, "date": day.isoformat()},
            "venue": {"id": str(venue_id), "name": venue_name, "city": city},
            "can_edit": access.role == "tour_manager", "checks": checks, "email": email}


# ------------------------------------------------------------------------------------------- email (#37)
class EmailPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    body: str | None = Field(default=None, min_length=1, max_length=20000)
    status: Literal["draft", "copied", "opened_mailto"] | None = None


@router.patch("/rider-emails/{email_id}")
async def patch_email(email_id: UUID, patch: EmailPatch, conn: psycopg.AsyncConnection = Depends(get_conn),
                      user_id: UUID = CurrentUser) -> dict:
    """The tour manager's edits and what they did with it (`copied` / `opened_mailto`); never sent (21 §5.4)."""
    cur = await conn.execute("SELECT c.tour_id FROM rider_emails e JOIN rider_audits a ON a.id = e.audit_id"
                             " JOIN concerts c ON c.id = a.concert_id WHERE e.id = %s", (email_id,))
    row = await cur.fetchone()
    if row is None:
        raise HTTPException(404, detail="nu există")
    await tour_access(conn, row[0], user_id, ("tour_manager",))
    cur = await conn.execute(
        "UPDATE rider_emails SET body = coalesce(%s, body), status = coalesce(%s, status) WHERE id = %s"
        " RETURNING id, to_email, subject, body, status", (patch.body, patch.status, email_id))
    r = await cur.fetchone()
    return {"id": str(r[0]), "to_email": r[1], "subject": r[2], "body": r[3], "status": r[4]}

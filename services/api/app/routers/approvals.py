"""Approve / Edit / Reject the Tour Radar proposals (23 §10, 01 §6, #45).

- setlist approved (or edited) → becomes the concert's planned `setlist`; the old order stays in the proposal
  (`previous_setlist`). When the tour manager edits the order, the 6 rules are warnings only.
- post approved (or edited) → its teaser is approved in the same step and can be downloaded; the text is
  copied by the tour manager. Nothing is posted automatically.
- reject → the reason (`comment`) is mandatory.
"""
from datetime import datetime, timezone
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict
from tourmind_common.events import apublish
from tourmind_common.setlist_rules import Song, check_rules

from .. import storage
from ..radar.access import Conn, CurrentUser, concert_access
from ..validation import schema_errors

router = APIRouter(tags=["approvals"])

TOUR_MANAGER = frozenset({"tour_manager"})
SCHEMAS = {"post": "post_proposal", "setlist": "setlist_proposal"}


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["approve", "edit", "reject"]
    edited_payload: dict | None = None
    comment: str | None = None


async def _setlist_songs(conn, concert_id) -> list[dict]:
    """Planned setlist with tempo, encore flag and whether the song has reaction data from a played concert."""
    cur = conn.cursor(row_factory=dict_row)
    await cur.execute(
        """SELECT sl.position, sl.song_id, sl.is_encore, s.ref, s.title, s.tempo,
                  EXISTS (SELECT 1 FROM reactions r JOIN concerts pc ON pc.id = r.concert_id
                          WHERE r.song_id = s.id AND NOT r.insufficient AND r.mean IS NOT NULL
                            AND pc.status = 'done' AND pc.date < c.date) AS has_data
           FROM setlist sl JOIN songs s ON s.id = sl.song_id JOIN concerts c ON c.id = sl.concert_id
           WHERE sl.concert_id = %s ORDER BY sl.position""", (concert_id,))
    return await cur.fetchall()


async def _apply_setlist(conn, concert_id, tour_id, order: list[str]) -> tuple[list[str], list[str]]:
    """Replaces the planned setlist; returns (applied order, rule warnings)."""
    current = await _setlist_songs(conn, concert_id)
    cur = await conn.execute("SELECT ref, id FROM songs WHERE tour_id = %s", (tour_id,))
    song_ids = dict(await cur.fetchall())
    unknown = [r for r in order if r not in song_ids]
    dupes = sorted({r for r in order if order.count(r) > 1})
    if unknown or dupes or not order:
        raise HTTPException(422, detail={"msg": "setlistul nu se poate aplica",
                                         "unknown_songs": unknown, "duplicates": dupes})
    songs = [Song(position=i, ref=r["ref"], title=r["title"], tempo=r["tempo"], is_encore=r["is_encore"],
                  score=1.0 if r["has_data"] else None) for i, r in enumerate(current, start=1)]
    warnings = [f"Regula {v.rule}: {v.message}" for v in check_rules(songs, order)] if songs else []
    encore = {r["ref"] for r in current if r["is_encore"]}
    await conn.execute("DELETE FROM setlist WHERE concert_id = %s", (concert_id,))
    for position, ref in enumerate(order, start=1):
        await conn.execute("INSERT INTO setlist (concert_id, position, song_id, is_encore) VALUES (%s, %s, %s, %s)",
                           (concert_id, position, song_ids[ref], ref in encore))
    return order, warnings


async def _approve_teaser(conn, request: Request, render_id, concert_id, user_id) -> dict | None:
    if render_id is None:
        return None
    cur = await conn.execute(
        """UPDATE renders SET status = 'approved', approved_by = %s, approved_at = now()
           WHERE id = %s AND kind = 'teaser' AND target_concert_id = %s
           RETURNING id, status, storage_key""", (user_id, render_id, concert_id))
    row = await cur.fetchone()
    if row is None:
        raise HTTPException(422, detail="teaserul propunerii nu există sau nu promovează acest concert")
    url = storage.presign_get("renders", row[2], settings=request.app.state.settings) if row[2] else None
    return {"id": str(row[0]), "status": row[1], "download_url": url}


@router.post("/approvals/{approval_id}/decision")
async def decide(approval_id: UUID, body: Decision, request: Request, conn=Conn, user_id: UUID = CurrentUser) -> dict:
    cur = await conn.execute("SELECT a.concert_id, c.tour_id FROM approvals a JOIN concerts c ON c.id = a.concert_id"
                             " WHERE a.id = %s", (approval_id,))
    row = await cur.fetchone()
    if row is None:
        raise HTTPException(404, detail="nu există")
    concert_id, tour_id = row
    await concert_access(conn, concert_id, user_id, TOUR_MANAGER)

    comment = (body.comment or "").strip() or None
    if body.decision == "reject" and comment is None:
        raise HTTPException(400, detail="la respingere, motivul (comment) e obligatoriu")
    if body.decision == "edit" and body.edited_payload is None:
        raise HTTPException(422, detail="la editare, trimite edited_payload")

    result: dict = {"warnings": [], "setlist": None, "teaser": None}
    async with conn.transaction():
        cur = conn.cursor(row_factory=dict_row)
        await cur.execute("SELECT * FROM approvals WHERE id = %s FOR UPDATE", (approval_id,))
        approval = await cur.fetchone()
        if approval["status"] != "proposed":
            raise HTTPException(409, detail=f"propunerea a fost deja decisă ({approval['status']})")
        kind = approval["kind"]
        if kind not in SCHEMAS:
            raise HTTPException(422, detail="aici se decid doar propunerile Tour Radar (postare, setlist)")

        final = approval["payload"]
        if body.decision == "edit":
            errors = schema_errors(SCHEMAS[kind], body.edited_payload)
            if errors:
                raise HTTPException(422, detail=errors)
            if body.edited_payload.get("target_concert_id") != str(concert_id):
                raise HTTPException(422, detail="target_concert_id nu poate fi schimbat")
            final = body.edited_payload

        if body.decision != "reject":
            if kind == "setlist":
                result["setlist"], result["warnings"] = await _apply_setlist(conn, concert_id, tour_id,
                                                                             final["setlist"])
            else:
                result["teaser"] = await _approve_teaser(conn, request, final.get("teaser_render_id"),
                                                         concert_id, user_id)

        status = {"approve": "approved", "edit": "edited", "reject": "rejected"}[body.decision]
        await cur.execute(
            """UPDATE approvals SET status = %s, edited_payload = %s, comment = %s, decided_by = %s, decided_at = %s
               WHERE id = %s RETURNING id, concert_id, kind, ref_id, payload, status, edited_payload, comment,
                                       decided_by, decided_at""",
            (status, Jsonb(final) if body.decision == "edit" else None, comment, user_id,
             datetime.now(timezone.utc), approval_id))
        saved = await cur.fetchone()
        await apublish(conn, "approval", id=str(approval_id), concert_id=str(concert_id), kind=kind, status=status)

    result["approval"] = {**saved, "id": str(saved["id"]), "concert_id": str(saved["concert_id"]),
                          "ref_id": str(saved["ref_id"]) if saved["ref_id"] else None,
                          "decided_by": str(saved["decided_by"]), "decided_at": saved["decided_at"].isoformat()}
    return result

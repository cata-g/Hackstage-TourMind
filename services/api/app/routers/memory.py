"""Tour Memory: songs, ingest panel, reactions, outputs (PRD 10-11)."""
import io
import json
from typing import Literal
from uuid import UUID

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field, model_validator
from starlette.concurrency import run_in_threadpool
from tourmind_common import jobs

from app import storage
from app.db import get_conn
from app.deps.permissions import Access, current_user_id, require_role, tour_access

router = APIRouter(tags=["memory"])

_PART_SIZE = 10 * 1024 * 1024


async def song_manager(song_id: UUID, conn: psycopg.AsyncConnection = Depends(get_conn),
                       user_id: UUID = Depends(current_user_id)) -> Access:
    """`require_role` only knows tour_id / concert_id, so a song is resolved to its tour first (404 if unknown)."""
    cur = await conn.execute("SELECT tour_id FROM songs WHERE id = %s", (song_id,))
    row = await cur.fetchone()
    if row is None:
        raise HTTPException(404, "nu există")
    return await tour_access(conn, row[0], user_id, {"tour_manager"})


def _is_wav(head: bytes) -> bool:
    """Type from content, not extension (00 §11)."""
    return len(head) >= 12 and head[:4] == b"RIFF" and head[8:12] == b"WAVE"


def _parse_sections(raw: bytes) -> bytes:
    try:
        doc = json.loads(raw)
    except ValueError as exc:
        raise HTTPException(422, f"sections is not valid JSON: {exc}") from exc
    if not isinstance(doc, dict) or not isinstance(doc.get("sections"), list):
        raise HTTPException(422, 'sections must look like {"bpm": 124, "sections": [{"start", "end", "label"}]}')
    return json.dumps(doc).encode()


@router.post("/songs/{song_id}/reference", status_code=202)
async def upload_reference(song_id: UUID, request: Request, file: UploadFile, sections: UploadFile | None = None,
                           conn: psycopg.AsyncConnection = Depends(get_conn),
                           _access: Access = Depends(song_manager)):
    """Reference WAV (+ optional manual sections, 02 §5.5) → MinIO, then `analyze_song` (TMI-01). Tour manager only."""
    cur = await conn.execute("SELECT tour_id FROM songs WHERE id = %s", (song_id,))
    row = await cur.fetchone()
    if row is None:
        raise HTTPException(404, "song not found")
    tour_id = row[0]
    if not _is_wav(await file.read(12)):
        raise HTTPException(415, "the reference must be a WAV file")
    await file.seek(0)
    sections_doc = _parse_sections(await sections.read()) if sections else None

    mc = storage.internal_client(request.app.state.settings)
    audio_key = storage.song_reference_key(tour_id, song_id)
    await run_in_threadpool(mc.put_object, "reference", audio_key, file.file, -1,
                            content_type="audio/wav", part_size=_PART_SIZE)
    if sections_doc is not None:
        await run_in_threadpool(mc.put_object, "reference", storage.song_sections_key(tour_id, song_id),
                                io.BytesIO(sections_doc), len(sections_doc), content_type="application/json")

    async with conn.transaction():
        await conn.execute("UPDATE songs SET reference_audio_key = %s WHERE id = %s", (audio_key, song_id))
        job_id = await jobs.aenqueue(conn, "analyze_song", {"song_id": str(song_id)})
    return {"job_id": job_id}



class PerformedSongIn(BaseModel):
    position: int = Field(ge=1)
    song_id: UUID
    start_t: float = Field(ge=0)
    end_t: float | None = None  # default: start_t + songs.duration_s

    @model_validator(mode="after")
    def _end_after_start(self):
        if self.end_t is not None and self.end_t <= self.start_t:
            raise ValueError("end_t must be after start_t")
        return self


class PerformedIn(BaseModel):
    songs: list[PerformedSongIn] = Field(min_length=1)


_UPSERT = """
INSERT INTO setlist_performed (concert_id, position, song_id, start_t, end_t, source)
SELECT %(concert)s, %(position)s, s.id, %(start_t)s, coalesce(%(end_t)s, %(start_t)s + s.duration_s), 'manual'
FROM songs s WHERE s.id = %(song)s
ON CONFLICT (concert_id, position) DO UPDATE
SET song_id = excluded.song_id, start_t = excluded.start_t, end_t = excluded.end_t, source = 'manual'
"""

# Clips synced by sound keep their offset inside the song; their place on the concert axis follows start_t (10 §8.4).
_REPLACE_SYNCED = """
UPDATE media m SET concert_offset_s = sp.start_t + m.offset_in_song_s
FROM setlist_performed sp
WHERE m.concert_id = %(concert)s AND m.status = 'placed' AND m.sync_method IN ('audio_song', 'audio_anchor', 'manual')
  AND sp.concert_id = m.concert_id AND sp.song_id = m.song_id
"""

# Media placed by capture time (or image) keep their concert moment; song and offset are looked up again (10 §8.5).
_RELOCATE_TIMED = """
UPDATE media m SET song_id = sp.song_id, offset_in_song_s = m.concert_offset_s - sp.start_t
FROM media m2
LEFT JOIN LATERAL (
    SELECT sp2.song_id, sp2.start_t FROM setlist_performed sp2
    WHERE sp2.concert_id = m2.concert_id AND m2.concert_offset_s BETWEEN sp2.start_t AND sp2.end_t
    ORDER BY sp2.start_t LIMIT 1
) sp ON true
WHERE m.id = m2.id AND m2.concert_id = %(concert)s AND m2.status = 'placed' AND m2.sync_method IN ('exif', 'visual')
"""

_SHIFT_WINDOWS = """
UPDATE media_windows w SET concert_t0 = m.concert_offset_s + w.t0, song_id = m.song_id
FROM media m WHERE w.media_id = m.id AND m.concert_id = %(concert)s AND m.status = 'placed'
"""


@router.put("/concerts/{concert_id}/performed")
async def put_performed(concert_id: UUID, body: PerformedIn, conn: psycopg.AsyncConnection = Depends(get_conn),
                        _access: Access = Depends(require_role("tour_manager"))):
    """Song starts entered by the tour manager (TMI-08); placed media follow the new starts."""
    p = {"concert": concert_id}
    async with conn.transaction():
        cur = await conn.execute("SELECT 1 FROM concerts WHERE id = %(concert)s FOR UPDATE", p)
        if await cur.fetchone() is None:
            raise HTTPException(404, "concert not found")
        for song in body.songs:
            cur = await conn.execute(_UPSERT, p | {"position": song.position, "song": song.song_id,
                                                   "start_t": song.start_t, "end_t": song.end_t})
            if cur.rowcount == 0:
                raise HTTPException(422, f"unknown song {song.song_id}")
        for statement in (_REPLACE_SYNCED, _RELOCATE_TIMED, _SHIFT_WINDOWS):
            await conn.execute(statement, p)
        job_id = await jobs.aenqueue(conn, "recompute_reactions", {}, concert_id=concert_id)
        cur = await conn.execute(
            "SELECT position, song_id, start_t, end_t, source FROM setlist_performed"
            " WHERE concert_id = %(concert)s ORDER BY position", p)
        rows = await cur.fetchall()
    return {
        "performed": [{"position": r[0], "song_id": str(r[1]), "start_t": float(r[2]), "end_t": float(r[3]),
                       "source": r[4]} for r in rows],
        "recompute_job_id": job_id,
    }


_TIMELINE = """
SELECT t, song_id, reaction, volume, singing, density, motion, n_sources, confidence
FROM reaction_timeline WHERE concert_id = %s ORDER BY t
"""

_SONG_REACTIONS = """
SELECT r.song_id, s.ref, s.title, sp.position, r.mean, r.peak, r.t_peak, r.n_clips, r.n_users, r.insufficient
FROM reactions r
JOIN songs s ON s.id = r.song_id
LEFT JOIN setlist_performed sp ON sp.concert_id = r.concert_id AND sp.song_id = r.song_id
WHERE r.concert_id = %s ORDER BY sp.position NULLS LAST, s.title
"""


def _f(value):
    return None if value is None else float(value)


@router.post("/concerts/{concert_id}/recompute-reactions", status_code=202)
async def recompute_reactions(concert_id: UUID, conn: psycopg.AsyncConnection = Depends(get_conn),
                              _access: Access = Depends(require_role("tour_manager"))):
    """On-demand recalculation (10 §10, TMI-11). Demonstrative concerts keep the seeded curve: 409."""
    cur = await conn.execute("SELECT data_label FROM concerts WHERE id = %s", (concert_id,))
    row = await cur.fetchone()
    if row is None:
        raise HTTPException(404, "concert not found")
    if row[0] == "demonstrativ":
        raise HTTPException(409, "reacțiile concertelor demonstrative vin din seed și nu se recalculează")
    async with conn.transaction():
        job_id = await jobs.aenqueue(conn, "recompute_reactions", {}, concert_id=concert_id)
    return {"job_id": job_id}


@router.get("/concerts/{concert_id}/reactions")
async def get_reactions(concert_id: UUID, conn: psycopg.AsyncConnection = Depends(get_conn),
                        _access: Access = Depends(require_role("tour_manager", "artist", "label"))):
    """`reaction_timeline` (every 10 s) and `reactions` (per song) for the report (20, 23)."""
    cur = await conn.execute(_TIMELINE, (concert_id,))
    timeline = [{"t": _f(t), "song_id": None if sid is None else str(sid), "reaction": _f(reaction),
                 "volume": _f(volume), "singing": _f(singing), "density": _f(density), "motion": _f(motion),
                 "n_sources": n, "confidence": conf}
                for t, sid, reaction, volume, singing, density, motion, n, conf in await cur.fetchall()]
    cur = await conn.execute(_SONG_REACTIONS, (concert_id,))
    songs = [{"song_id": str(sid), "ref": ref, "title": title, "position": pos, "mean": _f(mean), "peak": _f(peak),
              "t_peak": _f(t_peak), "n_clips": clips, "n_users": users, "insufficient": insufficient}
             for sid, ref, title, pos, mean, peak, t_peak, clips, users, insufficient in await cur.fetchall()]
    return {"concert_id": str(concert_id), "timeline": timeline, "reactions": songs}


OFFICIAL_KINDS = ("aftermovie", "teaser")  # reels and carousel are P1 (#53)


class OutputsIn(BaseModel):
    kinds: list[Literal["aftermovie", "teaser"]] = Field(min_length=1)
    target_concert_id: UUID | None = None
    # short = a 15 s 9:16 story of the aftermovie that shows every processed file once
    variant: Literal["default", "short"] = "default"


@router.post("/concerts/{concert_id}/outputs", status_code=202)
async def generate_outputs(concert_id: UUID, body: OutputsIn, conn: psycopg.AsyncConnection = Depends(get_conn),
                           _access: Access = Depends(require_role("tour_manager"))):
    """Official results (11 §3, TMM-10, TMM-11): one `queued` render per kind, then `montage_tour`."""
    kinds = list(dict.fromkeys(body.kinds))
    async with conn.transaction():
        render_ids = {}
        for kind in kinds:
            cur = await conn.execute(
                "INSERT INTO renders (concert_id, kind, target_concert_id, status) VALUES (%s, %s, %s, 'queued')"
                " RETURNING id", (concert_id, kind, body.target_concert_id if kind == "teaser" else None))
            render_ids[kind] = str((await cur.fetchone())[0])
        payload = {"kinds": kinds, "render_ids": render_ids}
        if body.variant != "default":
            payload["variant"] = body.variant
        if body.target_concert_id:
            payload["target_concert_id"] = str(body.target_concert_id)
        job_id = await jobs.aenqueue(conn, "montage_tour", payload, concert_id=concert_id)
    return {"job_id": job_id, "renders": render_ids}

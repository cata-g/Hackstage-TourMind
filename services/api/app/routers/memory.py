"""Tour Memory: songs, ingest panel, reactions, outputs (PRD 10-11)."""
import io
import json
from uuid import UUID

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile
from starlette.concurrency import run_in_threadpool
from tourmind_common import jobs

from app import storage
from app.db import get_conn

router = APIRouter(tags=["memory"])

_PART_SIZE = 10 * 1024 * 1024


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
                           conn: psycopg.AsyncConnection = Depends(get_conn)):
    """Reference WAV (+ optional manual sections, 02 §5.5) → MinIO, then `analyze_song` (TMI-01).

    TODO(#15): require_role(tour_manager).
    """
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

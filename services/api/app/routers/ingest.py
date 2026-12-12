"""Tour Memory processing panel and moderation (PRD 10 §13-§14, 01 §7-§8): figures, per-song coverage, media list, hide."""
from collections import Counter
from typing import Literal
from uuid import UUID

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel

from app import storage
from app.db import get_conn
from app.deps.permissions import Access, current_user_id, require_role, tour_access, _parse_uuid

router = APIRouter(tags=["ingest"])

STATUSES = ("uploaded", "processing", "placed", "unplaced", "failed", "duplicate")
SOURCES = ("fan", "pro", "team")
SOUND_SYNC = ("audio_song", "audio_anchor", "manual")  # clips placed by what they sound like, not only by capture time

_FIGURES = """
SELECT count(*) FILTER (WHERE status <> 'duplicate'),
       count(DISTINCT fan_id) FILTER (WHERE source = 'fan'),
       count(*) FILTER (WHERE type = 'video' AND status <> 'duplicate'),
       count(*) FILTER (WHERE type = 'video' AND status = 'placed'),
       count(*) FILTER (WHERE type = 'video' AND status = 'placed' AND sync_method = ANY(%(sound)s)),
       count(*) FILTER (WHERE type = 'photo' AND status <> 'duplicate'),
       count(*) FILTER (WHERE type = 'photo' AND status = 'placed')
FROM media WHERE concert_id = %(c)s
"""

_SONG_WINDOWS = """
SELECT sp.song_id, coalesce(m.fan_id, m.user_id, m.id)::text, w.concert_t0, w.concert_t0 + (w.t1 - w.t0)
FROM setlist_performed sp
JOIN media_windows w ON w.concert_id = sp.concert_id AND w.concert_t0 >= sp.start_t AND w.concert_t0 < sp.end_t
JOIN media m ON m.id = w.media_id
WHERE sp.concert_id = %s AND m.status = 'placed'
"""


def _pct(part: int, whole: int) -> float | None:
    return round(100.0 * part / whole, 1) if whole else None


def covered_seconds(spans: list[tuple[float, float]]) -> float:
    """Length of the union of [start, end) spans: two clips on the same moment count once."""
    total, end = 0.0, None
    for start, stop in sorted(spans):
        if end is None or start > end:
            total += stop - start
            end = stop
        elif stop > end:
            total += stop - end
            end = stop
    return round(total, 1)


@router.get("/concerts/{concert_id}/ingest")
async def ingest_panel(concert_id: UUID, conn: psycopg.AsyncConnection = Depends(get_conn),
                       _access: Access = Depends(require_role("tour_manager"))):
    """Processing figures and coverage per song. Demonstrative concerts have no media: their figures come from
    `concerts.demo_stats` (02 §5.6) and are labelled as such."""
    cur = await conn.execute("SELECT data_label, status, uploads_open, demo_stats FROM concerts WHERE id = %s",
                             (concert_id,))
    data_label, status, uploads_open, demo_stats = await cur.fetchone()
    base = {"concert_id": str(concert_id), "data_label": data_label, "status": status, "uploads_open": uploads_open}

    cur = await conn.execute(_FIGURES, {"c": concert_id, "sound": list(SOUND_SYNC)})
    files, fans, clips, clips_placed, clips_synced, photos, photos_placed = await cur.fetchone()
    cur = await conn.execute(
        "SELECT error, count(*) FROM media WHERE concert_id = %s AND error IS NOT NULL GROUP BY error ORDER BY 2 DESC",
        (concert_id,))
    errors = {code: n for code, n in await cur.fetchall()}
    cur = await conn.execute("SELECT status, count(*) FROM media WHERE concert_id = %s GROUP BY status", (concert_id,))
    by_status = {s: n for s, n in await cur.fetchall()}

    cur = await conn.execute(
        "SELECT sp.song_id, s.ref, s.title, sp.position, sp.start_t, sp.end_t FROM setlist_performed sp"
        " JOIN songs s ON s.id = sp.song_id WHERE sp.concert_id = %s ORDER BY sp.position", (concert_id,))
    songs = await cur.fetchall()
    cur = await conn.execute(_SONG_WINDOWS, (concert_id,))
    people: dict = {}
    spans: dict = {}
    for song_id, who, t0, t1 in await cur.fetchall():
        people.setdefault(song_id, set()).add(who)
        if t1 > t0:
            spans.setdefault(song_id, []).append((float(t0), float(t1)))
    coverage = [{"song_id": str(sid), "ref": ref, "title": title, "position": pos,
                 "start_t": None if start is None else float(start), "end_t": None if end is None else float(end),
                 "duration_s": None if start is None or end is None else round(float(end - start), 1),
                 "participants": len(people.get(sid, ())),
                 "covered_s": covered_seconds(spans.get(sid, []))}
                for sid, ref, title, pos, start, end in songs]

    figures = {
        "participants": fans, "files": files, "clips": clips, "clips_placed": clips_placed,
        "clips_synced": clips_synced, "synced_pct": _pct(clips_synced, clips),
        "photos": photos, "photos_placed": photos_placed,
        "errors_total": sum(errors.values()), "errors": errors, "by_status": by_status,
    }
    if demo_stats and not files:
        # figures of a demonstrative concert (no real media); only what demo_stats carries
        figures = {"participants": demo_stats.get("participants"), "files": None, "clips": demo_stats.get("clips"),
                   "clips_placed": demo_stats.get("clips_placed"), "clips_synced": demo_stats.get("clips_placed"),
                   "synced_pct": _pct(demo_stats.get("clips_placed") or 0, demo_stats.get("clips") or 0),
                   "photos": demo_stats.get("photos"), "photos_placed": None,
                   "errors_total": 0, "errors": {}, "by_status": {}}
    return {**base, "figures": figures, "coverage": coverage}


@router.get("/concerts/{concert_id}/media")
async def list_media(
    concert_id: UUID, request: Request,
    song_id: UUID | None = None,
    status: Literal["uploaded", "processing", "placed", "unplaced", "failed", "duplicate"] | None = None,
    source: Literal["fan", "pro", "team"] | None = None,
    limit: int = Query(200, ge=1, le=500),
    conn: psycopg.AsyncConnection = Depends(get_conn),
    access: Access = Depends(require_role("tour_manager", "artist")),
):
    """Media of a concert. The artist only sees what has the optional consent (01 §5, §8); the filter is in SQL."""
    where, params = ["m.concert_id = %(c)s"], {"c": concert_id, "limit": limit}
    if access.role == "artist":
        where.append("m.consent_promo")
    for column, value in (("m.song_id", song_id), ("m.status", status), ("m.source", source)):
        if value is not None:
            where.append(f"{column} = %({column.split('.')[1]})s")
            params[column.split(".")[1]] = value
    cur = await conn.execute(
        f"""SELECT m.id, m.type, m.source, m.status, m.error, m.song_id, s.title, m.concert_offset_s,
                   m.sync_confidence, m.hidden, m.consent_promo, m.duration_s, m.thumbs_prefix, m.proxy_key
            FROM media m LEFT JOIN songs s ON s.id = m.song_id
            WHERE {' AND '.join(where)}
            ORDER BY m.concert_offset_s NULLS LAST, m.created_at LIMIT %(limit)s""", params)
    settings = request.app.state.settings
    items = []
    for (mid, type_, src, st, err, sid, title, offset, conf, hidden, consent, duration, thumbs, proxy) in await cur.fetchall():
        key = storage.media_thumb_key(concert_id, mid, 0) if thumbs else (proxy if type_ == "photo" else None)
        items.append({
            "id": str(mid), "type": type_, "source": src, "status": st, "error": err,
            "song_id": None if sid is None else str(sid), "song_title": title,
            "concert_offset_s": None if offset is None else float(offset),
            "sync_confidence": None if conf is None else float(conf),
            "duration_s": None if duration is None else float(duration),
            "hidden": hidden, "consent_promo": consent,
            "preview_url": storage.presign_get("derived", key, settings=settings) if key else None,
        })
    return {"concert_id": str(concert_id), "count": len(items), "media": items}


class HideBody(BaseModel):
    hidden: bool


async def require_media_manager(request: Request, conn: psycopg.AsyncConnection = Depends(get_conn),
                                user_id: UUID = Depends(current_user_id)) -> Access:
    """Role check keyed on the media's tour (media -> concert -> tour), tour manager only."""
    media_id = _parse_uuid(request.path_params["media_id"], "media_id")
    cur = await conn.execute(
        "SELECT c.tour_id FROM media m JOIN concerts c ON c.id = m.concert_id WHERE m.id = %s", (media_id,))
    row = await cur.fetchone()
    if row is None:
        raise HTTPException(404, detail="nu există")
    return await tour_access(conn, row[0], user_id, {"tour_manager"})


@router.patch("/media/{media_id}")
async def hide_media(media_id: UUID, body: HideBody, conn: psycopg.AsyncConnection = Depends(get_conn),
                     _access: Access = Depends(require_media_manager)):
    """A hidden media no longer enters any montage but stays in the reaction statistics (01 §7)."""
    cur = await conn.execute("UPDATE media SET hidden = %s WHERE id = %s RETURNING id, hidden", (body.hidden, media_id))
    mid, hidden = await cur.fetchone()
    return {"id": str(mid), "hidden": hidden}

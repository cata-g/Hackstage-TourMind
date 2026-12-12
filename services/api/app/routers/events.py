"""`GET /api/events`: status changes of media and jobs as Server-Sent Events.

Postgres LISTEN/NOTIFY instead of polling: events arrive within milliseconds of the commit,
with no extra table and no polling load. One LISTEN connection per open stream is fine at demo scale.
"""
import json
from uuid import UUID

import psycopg
from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from tourmind_common.events import CHANNEL

from app.db import get_conn
from app.deps.fan import fan_by_token, not_found

router = APIRouter(tags=["events"])

HEARTBEAT_S = 15


def _matches(event: dict, concert_id: UUID | None, fan_id: str | None = None) -> bool:
    if fan_id is not None:  # a fan only ever sees events about their own media (01 §4)
        return event.get("fan_id") == fan_id
    return concert_id is None or event.get("concert_id") == str(concert_id)


@router.get("/events")
async def events(request: Request, concert_id: UUID | None = None, fan_token: str | None = None,
                 conn: psycopg.AsyncConnection = Depends(get_conn)):
    # TODO(#15): require a member session for the unfiltered stream.
    fan_id = None
    if fan_token is not None:
        fan = await fan_by_token(conn, fan_token)
        if fan is None:
            raise not_found()  # same 404 as every other wrong token: never confirms a token exists
        fan_id = str(fan.id)
    database_url = request.app.state.settings.database_url

    async def stream():
        async with await psycopg.AsyncConnection.connect(database_url, autocommit=True) as conn:
            await conn.execute(f"LISTEN {CHANNEL}")
            yield ": connected\n\n"
            while not await request.is_disconnected():
                async for notify in conn.notifies(timeout=HEARTBEAT_S):
                    event = json.loads(notify.payload)
                    if _matches(event, concert_id, fan_id):
                        yield f"event: {event.get('type', 'message')}\ndata: {notify.payload}\n\n"
                yield ": ping\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

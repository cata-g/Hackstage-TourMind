"""`GET /api/events`: status changes of media and jobs as Server-Sent Events.

Postgres LISTEN/NOTIFY instead of polling: events arrive within milliseconds of the commit,
with no extra table and no polling load. One LISTEN connection per open stream is fine at demo scale.
"""
import json
from uuid import UUID

import psycopg
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from tourmind_common.events import CHANNEL

router = APIRouter(tags=["events"])

HEARTBEAT_S = 15


def _matches(event: dict, concert_id: UUID | None) -> bool:
    return concert_id is None or event.get("concert_id") == str(concert_id)


@router.get("/events")
async def events(request: Request, concert_id: UUID | None = None, fan_token: str | None = None):
    # TODO(#15): require a member session. TODO(#16): resolve fan_token to the fan and keep only
    # events about that fan's own media (`event["fan_id"]`).
    if fan_token is not None:
        raise HTTPException(501, "fan_token filtering comes with #16")
    database_url = request.app.state.settings.database_url

    async def stream():
        async with await psycopg.AsyncConnection.connect(database_url, autocommit=True) as conn:
            await conn.execute(f"LISTEN {CHANNEL}")
            yield ": connected\n\n"
            while not await request.is_disconnected():
                async for notify in conn.notifies(timeout=HEARTBEAT_S):
                    event = json.loads(notify.payload)
                    if _matches(event, concert_id):
                        yield f"event: {event.get('type', 'message')}\ndata: {notify.payload}\n\n"
                yield ": ping\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

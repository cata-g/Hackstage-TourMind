"""Status events (media, jobs) sent with Postgres NOTIFY and streamed by the API as SSE (`GET /api/events`).

NOTIFY is delivered when the surrounding transaction commits, so listeners never see a status
that was rolled back.
"""
import json

CHANNEL = "tourmind_events"
_SQL = "SELECT pg_notify(%s, %s)"


def _payload(event_type: str, data: dict) -> str:
    return json.dumps({"type": event_type, **data}, default=str)


def publish(conn, event_type: str, **data) -> None:
    conn.execute(_SQL, (CHANNEL, _payload(event_type, data)))


async def apublish(aconn, event_type: str, **data) -> None:
    await aconn.execute(_SQL, (CHANNEL, _payload(event_type, data)))

"""Session cookies for tests that call role-protected endpoints on the real app (`api_url`)."""
import uuid

import psycopg

from app.config import Settings
from app.deps.permissions import SESSION_COOKIE, encode_session


def member_headers(conn: psycopg.Connection, tour_id, role: str = "tour_manager",
                   settings: Settings | None = None) -> dict[str, str]:
    """Creates a user with `role` on the tour and returns the `Cookie` header of their session.

    The cookie is signed with the same default secret as `create_app(Settings(...))` in the `api_url` fixture,
    so no login round trip (and no password hashing) is needed.
    """
    user = conn.execute("INSERT INTO users (email, name, password_hash) VALUES (%s, %s, 'test-only') RETURNING id",
                        (f"{role}-{uuid.uuid4().hex[:8]}@tourmind.demo", role)).fetchone()[0]
    conn.execute("INSERT INTO tour_members (tour_id, user_id, role) VALUES (%s, %s, %s)", (tour_id, user, role))
    return {"Cookie": f"{SESSION_COOKIE}={encode_session(user, settings or Settings())}"}

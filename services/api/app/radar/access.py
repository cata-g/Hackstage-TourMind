"""Who may use Tour Radar (01 §4): tour manager everything; artist and label read, without costs.

The role is read from `tour_members` on every request. Logging in and the session cookie are #15:
`current_user_id` is the single point where that issue plugs in its dependency. Until then it answers
401, and tests override it with `app.dependency_overrides`.
"""
from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

import psycopg
from fastapi import Depends, HTTPException

from ..db import get_conn

READ_ROLES = frozenset({"tour_manager", "artist", "label"})


async def current_user_id() -> UUID:
    raise HTTPException(401, detail="autentificare necesară")


@dataclass(frozen=True)
class Access:
    user_id: UUID
    tour_id: UUID
    role: str

    @property
    def sees_costs(self) -> bool:
        return self.role == "tour_manager"


async def _role(conn: psycopg.AsyncConnection, tour_id, user_id) -> str | None:
    cur = await conn.execute("SELECT role FROM tour_members WHERE tour_id = %s AND user_id = %s", (tour_id, user_id))
    row = await cur.fetchone()
    return row[0] if row else None


async def _check(conn, tour_id, user_id, roles: frozenset[str]) -> Access:
    role = await _role(conn, tour_id, user_id)
    if role is None:
        # not a member: do not confirm the tour or concert exists
        raise HTTPException(404, detail="nu există")
    if role not in roles:
        raise HTTPException(403, detail="rolul tău nu are acces la această acțiune")
    return Access(user_id=user_id, tour_id=tour_id, role=role)


async def tour_access(conn, tour_id: UUID, user_id: UUID, roles: frozenset[str] = READ_ROLES) -> Access:
    return await _check(conn, tour_id, user_id, roles)


async def concert_tour_id(conn, concert_id: UUID) -> UUID:
    cur = await conn.execute("SELECT tour_id FROM concerts WHERE id = %s", (concert_id,))
    row = await cur.fetchone()
    if row is None:
        raise HTTPException(404, detail="nu există")
    return row[0]


async def concert_access(conn, concert_id: UUID, user_id: UUID, roles: frozenset[str] = READ_ROLES) -> Access:
    return await _check(conn, await concert_tour_id(conn, concert_id), user_id, roles)


CurrentUser = Depends(current_user_id)
Conn = Depends(get_conn)

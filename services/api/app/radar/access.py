"""Who may use Tour Radar (01 §4): tour manager everything; artist and label read, without costs.

Delegates session decoding and `tour_members` lookup to `app.deps.permissions` (#15).
"""
from __future__ import annotations

from uuid import UUID

from fastapi import Depends

from ..db import get_conn
from ..deps.permissions import Access, concert_tour_id, current_user_id
from ..deps.permissions import concert_access as _concert_access
from ..deps.permissions import tour_access as _tour_access

READ_ROLES = frozenset({"tour_manager", "artist", "label"})


async def tour_access(conn, tour_id: UUID, user_id: UUID, roles: frozenset[str] = READ_ROLES) -> Access:
    return await _tour_access(conn, tour_id, user_id, roles)


async def concert_access(conn, concert_id: UUID, user_id: UUID, roles: frozenset[str] = READ_ROLES) -> Access:
    return await _concert_access(conn, concert_id, user_id, roles)


CurrentUser = Depends(current_user_id)
Conn = Depends(get_conn)

__all__ = ["Access", "Conn", "CurrentUser", "READ_ROLES", "concert_access", "concert_tour_id",
           "current_user_id", "tour_access"]

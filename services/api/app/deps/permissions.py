"""Member authentication, per-tour roles and cost stripping (PRD 01, #15).

Sessions live in a signed `httpOnly` cookie (`tm_session`), so no extra table or Redis is needed.
When `DEMO_MODE=1`, the cookie may carry a `demo_role` set by `POST /api/demo/switch-role`; every
endpoint reading roles through `require_role` / `tour_access` / `concert_access` enforces it on the server.
"""
from __future__ import annotations

import base64
import contextvars
import hashlib
import hmac
import json
import time
from dataclasses import dataclass
from typing import Any
from uuid import UUID

import psycopg
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from fastapi import Depends, HTTPException, Request, Response

from ..config import Settings
from ..db import get_conn

SESSION_COOKIE = "tm_session"
SESSION_TTL_SECONDS = 7 * 24 * 3600

MEMBER_ROLES = frozenset({"tour_manager", "artist", "crew", "label", "photographer"})
DEMO_SWITCH_ROLES = frozenset({"tour_manager", "artist", "crew", "label"})

COST_KEYS = frozenset({
    "cost_total_ron",
    "cost_source",
    "cost_missing_message",
    "fees_pct",
    "net_price",
    "break_even",
    "break_even_alert",
    "rent_price_ron",
    "budget",
    "budget_lines",
    "amount_ron",
    "daily_rate_ron",
    "per_diem_ron",
    "accommodation_ron",
})

INVALID_CREDENTIALS_DETAIL = "email sau parolă incorectă"
AUTH_REQUIRED_DETAIL = "autentificare necesară"

_ph = PasswordHasher()
_DUMMY_HASH = _ph.hash("tourmind-dummy-password-for-uniform-timing")

# Propagates demo_role across dependencies within a single request without changing existing signatures.
_demo_role_var: contextvars.ContextVar[str | None] = contextvars.ContextVar("tourmind_demo_role", default=None)


def hash_password(password: str) -> str:
    return _ph.hash(password)


async def verify_password(conn: psycopg.AsyncConnection, password: str, password_hash: str | None) -> bool:
    """Verifies Argon2 (`$argon2…`) or bcrypt (`$2a$` / `$2b$` via pgcrypto); runs dummy verify if missing."""
    if not password_hash:
        try:
            _ph.verify(_DUMMY_HASH, password)
        except VerifyMismatchError:
            pass
        return False
    if password_hash.startswith("$argon2"):
        try:
            return _ph.verify(password_hash, password)
        except (VerifyMismatchError, VerificationError, InvalidHashError):
            return False
    if password_hash.startswith(("$2a$", "$2b$", "$2y$")):
        cur = await conn.execute("SELECT crypt(%s, %s) = %s", (password, password_hash, password_hash))
        row = await cur.fetchone()
        return bool(row and row[0])
    try:
        _ph.verify(_DUMMY_HASH, password)
    except VerifyMismatchError:
        pass
    return False


def _b64e(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64d(token: str) -> bytes:
    pad = "=" * (-len(token) % 4)
    return base64.urlsafe_b64decode(token + pad)


def _secret(settings: Settings) -> bytes:
    return (settings.session_secret or "tourmind-local-session-secret").encode("utf-8")


def encode_session(user_id: UUID, settings: Settings, *, demo_role: str | None = None,
                   ttl_seconds: int = SESSION_TTL_SECONDS) -> str:
    payload: dict[str, Any] = {"uid": str(user_id), "exp": int(time.time()) + ttl_seconds}
    if demo_role:
        payload["demo_role"] = demo_role
    body = _b64e(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    sig = _b64e(hmac.new(_secret(settings), body.encode("ascii"), hashlib.sha256).digest())
    return f"{body}.{sig}"


def decode_session(raw_cookie: str | None, settings: Settings) -> tuple[UUID, str | None] | None:
    if not raw_cookie or "." not in raw_cookie:
        return None
    body, sig = raw_cookie.split(".", 1)
    expected = _b64e(hmac.new(_secret(settings), body.encode("ascii"), hashlib.sha256).digest())
    if not hmac.compare_digest(sig, expected):
        return None
    try:
        data = json.loads(_b64d(body))
        if int(data["exp"]) <= int(time.time()):
            return None
        uid = UUID(data["uid"])
    except Exception:
        return None
    demo_role = data.get("demo_role") if settings.demo_mode else None
    if demo_role is not None and demo_role not in MEMBER_ROLES:
        demo_role = None
    return uid, demo_role


def set_session_cookie(response: Response, user_id: UUID, settings: Settings, *,
                       demo_role: str | None = None) -> None:
    token = encode_session(user_id, settings, demo_role=demo_role)
    response.set_cookie(
        key=SESSION_COOKIE,
        value=token,
        max_age=SESSION_TTL_SECONDS,
        path="/",
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
    )


def clear_session_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        key=SESSION_COOKIE,
        path="/",
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
    )


def active_demo_role() -> str | None:
    return _demo_role_var.get()


async def current_user_id(request: Request):
    """FastAPI dependency returning the logged-in user's UUID from the session cookie (or 401)."""
    parsed = decode_session(request.cookies.get(SESSION_COOKIE), request.app.state.settings)
    if parsed is None:
        raise HTTPException(401, detail=AUTH_REQUIRED_DETAIL)
    uid, demo_role = parsed
    token = _demo_role_var.set(demo_role)
    try:
        yield uid
    finally:
        _demo_role_var.reset(token)


@dataclass(frozen=True)
class Access:
    user_id: UUID
    tour_id: UUID
    role: str

    @property
    def sees_costs(self) -> bool:
        return self.role == "tour_manager"


async def member_role(conn: psycopg.AsyncConnection, tour_id: UUID, user_id: UUID) -> str | None:
    cur = await conn.execute(
        "SELECT role FROM tour_members WHERE tour_id = %s AND user_id = %s",
        (tour_id, user_id),
    )
    row = await cur.fetchone()
    if row is None:
        return None
    override = _demo_role_var.get()
    return override if override in MEMBER_ROLES else row[0]


async def tour_access(conn: psycopg.AsyncConnection, tour_id: UUID, user_id: UUID,
                      roles: frozenset[str] | set[str] = MEMBER_ROLES) -> Access:
    role = await member_role(conn, tour_id, user_id)
    if role is None:
        raise HTTPException(404, detail="nu există")
    if role not in roles:
        raise HTTPException(403, detail="rolul tău nu are acces la această acțiune")
    return Access(user_id=user_id, tour_id=tour_id, role=role)


async def concert_tour_id(conn: psycopg.AsyncConnection, concert_id: UUID) -> UUID:
    cur = await conn.execute("SELECT tour_id FROM concerts WHERE id = %s", (concert_id,))
    row = await cur.fetchone()
    if row is None:
        raise HTTPException(404, detail="nu există")
    return row[0]


async def concert_access(conn: psycopg.AsyncConnection, concert_id: UUID, user_id: UUID,
                         roles: frozenset[str] | set[str] = MEMBER_ROLES) -> Access:
    return await tour_access(conn, await concert_tour_id(conn, concert_id), user_id, roles)


def _parse_uuid(raw: Any, field: str) -> UUID:
    if isinstance(raw, UUID):
        return raw
    try:
        return UUID(str(raw))
    except ValueError as exc:
        raise HTTPException(422, detail=f"{field} invalid") from exc


def require_role(*roles: str):
    """FastAPI dependency checking the caller's role on the request's `tour_id` or `concert_id`."""
    allowed = frozenset(roles) if roles else MEMBER_ROLES

    async def _dep(
        request: Request,
        conn: psycopg.AsyncConnection = Depends(get_conn),
        user_id: UUID = Depends(current_user_id),
    ) -> Access:
        if "tour_id" in request.path_params:
            return await tour_access(conn, _parse_uuid(request.path_params["tour_id"], "tour_id"), user_id, allowed)
        if "concert_id" in request.path_params:
            return await concert_access(conn, _parse_uuid(request.path_params["concert_id"], "concert_id"),
                                        user_id, allowed)
        q_tid = request.query_params.get("tour_id")
        if q_tid:
            return await tour_access(conn, _parse_uuid(q_tid, "tour_id"), user_id, allowed)
        q_cid = request.query_params.get("concert_id")
        if q_cid:
            return await concert_access(conn, _parse_uuid(q_cid, "concert_id"), user_id, allowed)
        raise RuntimeError("require_role requires tour_id or concert_id in path or query params")

    return _dep


def strip_costs(payload: Any, role: str | None = None) -> Any:
    """Recursively strips cost, budget and fee fields unless `role == 'tour_manager'` (01 §4)."""
    if role == "tour_manager":
        return payload
    if isinstance(payload, dict):
        return {k: strip_costs(v, role) for k, v in payload.items() if k not in COST_KEYS}
    if isinstance(payload, list):
        return [strip_costs(v, role) for v in payload]
    return payload


CurrentUser = Depends(current_user_id)
Conn = Depends(get_conn)

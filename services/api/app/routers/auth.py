"""Login, roles on the tour, permissions and demo role switcher (PRD 01, #15)."""
from __future__ import annotations

import secrets
from typing import Literal
from uuid import UUID

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from ..config import Settings
from ..deps.permissions import (
    AUTH_REQUIRED_DETAIL,
    INVALID_CREDENTIALS_DETAIL,
    SESSION_COOKIE,
    Access,
    Conn,
    CurrentUser,
    active_demo_role,
    clear_session_cookie,
    decode_session,
    hash_password,
    require_role,
    set_session_cookie,
    verify_password,
)

router = APIRouter(tags=["auth"])

TourRole = Literal["tour_manager", "artist", "crew", "label", "photographer"]
DemoSwitchRole = Literal["tour_manager", "artist", "crew", "label", "photographer"]


class LoginIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=256)


class AddMemberIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=320)
    role: TourRole
    name: str | None = Field(default=None, max_length=200)
    password: str | None = Field(default=None, min_length=1, max_length=256)

    @field_validator("email")
    @classmethod
    def _clean_email(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if "@" not in cleaned or cleaned.startswith("@") or cleaned.endswith("@"):
            raise ValueError("email invalid")
        return cleaned


class SwitchRoleIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: DemoSwitchRole | None


async def _me_payload(conn: psycopg.AsyncConnection, user_id: UUID, settings: Settings, *,
                      demo_role: str | None) -> dict:
    cur = await conn.execute("SELECT id, email, name FROM users WHERE id = %s", (user_id,))
    user = await cur.fetchone()
    if user is None:
        raise HTTPException(401, detail=AUTH_REQUIRED_DETAIL)
    tcur = await conn.execute(
        """
        SELECT tm.tour_id, t.name, t.artist_name, tm.role
        FROM tour_members tm
        JOIN tours t ON t.id = tm.tour_id
        WHERE tm.user_id = %s
        ORDER BY t.created_at, t.name
        """,
        (user_id,),
    )
    rows = await tcur.fetchall()
    effective_override = demo_role if settings.demo_mode else None
    tours = [
        {
            "tour_id": str(tid),
            "name": tname,
            "artist_name": artist_name,
            "role": effective_override or db_role,
            "member_role": db_role,
        }
        for tid, tname, artist_name, db_role in rows
    ]
    return {
        "id": str(user[0]),
        "email": user[1],
        "name": user[2],
        "demo_mode": settings.demo_mode,
        "demo_role": effective_override,
        "tours": tours,
    }


@router.post("/auth/login")
async def login(body: LoginIn, request: Request, response: Response, conn=Conn) -> dict:
    settings: Settings = request.app.state.settings
    email = body.email.strip().lower()
    cur = await conn.execute("SELECT id, password_hash FROM users WHERE lower(email) = %s", (email,))
    row = await cur.fetchone()
    ok = await verify_password(conn, body.password, row[1] if row else None)
    if row is None or not ok:
        raise HTTPException(401, detail=INVALID_CREDENTIALS_DETAIL)
    user_id: UUID = row[0]
    set_session_cookie(response, user_id, settings)
    return await _me_payload(conn, user_id, settings, demo_role=None)


@router.post("/auth/logout")
async def logout(request: Request, response: Response) -> dict:
    clear_session_cookie(response, request.app.state.settings)
    return {"ok": True}


@router.get("/me")
async def get_me(request: Request, conn=Conn, user_id: UUID = CurrentUser) -> dict:
    settings: Settings = request.app.state.settings
    return await _me_payload(conn, user_id, settings, demo_role=active_demo_role())


@router.post("/tours/{tour_id}/members", status_code=201)
async def add_tour_member(tour_id: UUID, body: AddMemberIn, request: Request, conn=Conn,
                          _access: Access = Depends(require_role("tour_manager"))) -> dict:
    settings: Settings = request.app.state.settings
    async with conn.transaction():
        cur = await conn.execute("SELECT id, email, name FROM users WHERE lower(email) = %s", (body.email,))
        row = await cur.fetchone()
        if row is None:
            raw_pwd = body.password or settings.demo_password or secrets.token_urlsafe(24)
            default_name = (body.name or body.email.split("@", 1)[0]).strip()
            ins = await conn.execute(
                "INSERT INTO users (email, name, password_hash) VALUES (%s, %s, %s) RETURNING id, email, name",
                (body.email, default_name, hash_password(raw_pwd)),
            )
            row = await ins.fetchone()
        target_id, target_email, target_name = row[0], row[1], row[2]
        await conn.execute(
            """
            INSERT INTO tour_members (tour_id, user_id, role)
            VALUES (%s, %s, %s)
            ON CONFLICT (tour_id, user_id) DO UPDATE SET role = EXCLUDED.role
            """,
            (tour_id, target_id, body.role),
        )
    return {
        "tour_id": str(tour_id),
        "user_id": str(target_id),
        "email": target_email,
        "name": target_name,
        "role": body.role,
    }


_SWITCH_OPENAPI = {
    "requestBody": {
        "required": True,
        "content": {
            "application/json": {
                "schema": SwitchRoleIn.model_json_schema(),
            }
        },
    }
}


@router.post("/demo/switch-role", openapi_extra=_SWITCH_OPENAPI)
async def demo_switch_role(request: Request, response: Response, conn=Conn) -> dict:
    """Switches the session role for live demo presentation; answers 404 when `DEMO_MODE` is off (01 §10)."""
    settings: Settings = request.app.state.settings
    if not settings.demo_mode:
        raise HTTPException(404, detail="nu există")
    parsed = decode_session(request.cookies.get(SESSION_COOKIE), settings)
    if parsed is None:
        raise HTTPException(401, detail=AUTH_REQUIRED_DETAIL)
    user_id, _ = parsed
    try:
        payload = await request.json()
        body = SwitchRoleIn.model_validate(payload)
    except (ValueError, ValidationError) as exc:
        raise HTTPException(422, detail=str(exc)) from exc
    out = await _me_payload(conn, user_id, settings, demo_role=body.role)
    set_session_cookie(response, user_id, settings, demo_role=body.role)
    return out

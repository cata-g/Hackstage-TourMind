"""Fan session from the QR (01 §3, §5, #16): a random token, stored only as its SHA-256.

The token travels in the personal link `/f/{fan_token}`, in the `tm_fan` cookie or in the
`X-Fan-Token` header. A wrong, unknown or other fan's token always gets the same 404,
so the API never confirms that a token exists.
"""
from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass
from uuid import UUID

import psycopg
from fastapi import Depends, HTTPException, Request

from ..db import get_conn

FAN_COOKIE = "tm_fan"
FAN_HEADER = "x-fan-token"
FAN_COOKIE_MAX_AGE = 180 * 24 * 3600
TOKEN_BYTES = 32
NOT_FOUND_DETAIL = "nu există"


@dataclass(frozen=True)
class Fan:
    id: UUID
    concert_id: UUID
    consent_promo: bool
    consent_version: str


def new_token() -> str:
    return secrets.token_urlsafe(TOKEN_BYTES)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def not_found() -> HTTPException:
    return HTTPException(404, detail=NOT_FOUND_DETAIL)


async def fan_by_token(conn: psycopg.AsyncConnection, token: str | None) -> Fan | None:
    if not token or len(token) > 128:
        return None
    cur = await conn.execute(
        "SELECT id, concert_id, consent_promo, consent_version FROM fans WHERE token_hash = %s",
        (hash_token(token),),
    )
    row = await cur.fetchone()
    return Fan(*row) if row else None


def token_from_request(request: Request) -> str | None:
    return (request.path_params.get("fan_token")
            or request.headers.get(FAN_HEADER)
            or request.cookies.get(FAN_COOKIE))


async def require_fan(request: Request, conn: psycopg.AsyncConnection = Depends(get_conn)) -> Fan:
    """Used by the fan routes, the upload (#19) and the personal montage (#29).

    A browser that already holds a fan session cannot open another fan's link (TC-ROL-12): a cookie that
    differs from the token in the URL is answered like an unknown token. A fresh browser (no cookie) can
    open the link, which is how the personal link works from another device (ROL-06).
    """
    in_url, cookie = request.path_params.get("fan_token"), request.cookies.get(FAN_COOKIE)
    if in_url and cookie and cookie != in_url:
        raise not_found()
    fan = await fan_by_token(conn, token_from_request(request))
    if fan is None:
        raise not_found()
    return fan


async def optional_fan(request: Request, conn: psycopg.AsyncConnection = Depends(get_conn)) -> Fan | None:
    return await fan_by_token(conn, token_from_request(request))

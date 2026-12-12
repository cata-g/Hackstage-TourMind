from typing import AsyncIterator

import psycopg
from fastapi import Request
from psycopg_pool import AsyncConnectionPool


def create_pool(database_url: str) -> AsyncConnectionPool:
    # autocommit: endpoints open `async with conn.transaction()` where they need one
    return AsyncConnectionPool(database_url, min_size=1, max_size=10, open=False, kwargs={"autocommit": True})


async def get_conn(request: Request) -> AsyncIterator[psycopg.AsyncConnection]:
    async with request.app.state.pool.connection() as conn:
        yield conn

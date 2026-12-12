"""The /dev test page exists only with DEV_TOOLS=1 and gives a tour manager session on a fresh concert."""
import asyncio

import httpx
import psycopg
import pytest

from app.config import Settings
from app.main import create_app
from tests.support.db import db_url  # noqa: F401  (fixture)

pytestmark = pytest.mark.integration


def _call(settings, fn):
    async def go():
        app = create_app(settings)
        async with app.router.lifespan_context(app):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="https://localhost") as client:
                return await fn(client)
    loop = asyncio.SelectorEventLoop()
    try:
        return loop.run_until_complete(go())
    finally:
        loop.close()


def test_dev_page_is_absent_without_dev_tools(db_url):
    async def go(client):
        return (await client.get("/dev")).status_code, (await client.post("/dev/setup", json={"duration_s": 10})).status_code

    assert _call(Settings(database_url=db_url, dev_tools=False), go) == (404, 404)


def test_dev_setup_creates_a_concert_and_a_tour_manager_session(db_url):
    async def go(client):
        page = await client.get("/dev")
        setup = await client.post("/dev/setup", json={"title": "Ecou", "duration_s": 170})
        status = await client.get(f"/dev/concerts/{setup.json()['concert_id']}/status")
        anonymous = await httpx.AsyncClient(transport=client._transport, base_url="https://localhost").get(
            f"/dev/concerts/{setup.json()['concert_id']}/status")
        return page, setup, status, anonymous

    page, setup, status, anonymous = _call(Settings(database_url=db_url, dev_tools=True), go)
    assert page.status_code == 200 and "Test aftermovie" in page.text
    assert setup.status_code == 200 and "tm_session=" in setup.headers["set-cookie"]
    assert status.status_code == 200 and status.json() == {"song_analysed": False, "bpm": None, "media": [], "renders": []}
    assert anonymous.status_code == 401  # the status needs the tour manager session
    with psycopg.connect(db_url) as conn:
        role, uploads_open, aftermovie = conn.execute(
            "SELECT tm.role, c.uploads_open, t.aftermovie_song_id IS NOT NULL FROM concerts c"
            " JOIN tours t ON t.id = c.tour_id JOIN tour_members tm ON tm.tour_id = t.id WHERE c.id = %s",
            (setup.json()["concert_id"],)).fetchone()
    assert (role, uploads_open, aftermovie) == ("tour_manager", True, True)

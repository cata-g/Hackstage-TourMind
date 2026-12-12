"""#43: ticket sales import, /radar endpoints, manual costs and cost stripping (T23 §1, TC-ROL-06).

Runs with TODAY_OVERRIDE=2027-02-28 on the D01 demo data (tests/support/radar_data.py) until `make seed` (#14).
Logging in is #15: the tests choose the user through the `current_user_id` dependency.
"""
import asyncio
import socket
import threading
import time
from datetime import date
from uuid import UUID

import httpx
import psycopg
import pytest
import uvicorn
from fastapi import Request

from app.config import Settings
from app.main import create_app
from app.radar.access import current_user_id
from tests.support.db import db_url  # noqa: F401  (fixture)
from tests.support.radar_data import seed_radar, ticket_sales_csv

pytestmark = pytest.mark.integration

COST_KEYS = {"cost_total_ron", "fees_pct", "net_price", "break_even", "rent_price_ron"}


@pytest.fixture(scope="module")
def world(db_url):
    with psycopg.connect(db_url, autocommit=True) as conn:
        return seed_radar(conn)


@pytest.fixture(scope="module")
def api_url(db_url):
    app = create_app(Settings(database_url=db_url, today_override=date(2027, 2, 28)))

    async def user_from_header(request: Request) -> UUID:
        return UUID(request.headers["x-test-user"])

    app.dependency_overrides[current_user_id] = user_from_header
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))

    def serve():
        loop = asyncio.SelectorEventLoop()  # psycopg async needs a selector loop (Windows defaults to proactor)
        asyncio.set_event_loop(loop)
        loop.run_until_complete(server.serve())

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started:
        assert time.monotonic() < deadline, "api did not start"
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(5)


@pytest.fixture(scope="module")
def as_user(api_url, world):
    def client(who: str) -> httpx.Client:
        return httpx.Client(base_url=api_url, timeout=10, headers={"x-test-user": str(world["users"][who])})
    return client


@pytest.fixture(scope="module")
def first_import(as_user, world):
    with as_user("tm") as tm:
        resp = tm.post(f"/api/tours/{world['tour']}/ticket-sales", content=ticket_sales_csv(),
                       headers={"content-type": "text/csv"})
    assert resp.status_code == 200, resp.text
    return resp.json()


def _keys(value):
    if isinstance(value, dict):
        for k, v in value.items():
            yield k
            yield from _keys(v)
    elif isinstance(value, list):
        for v in value:
            yield from _keys(v)


def _concert(radar: dict, code: str) -> dict:
    return next(c for c in radar["concerts"] if c["code"] == code)


def test_tc_tr_01_csv_import_is_an_upsert_and_queues_recompute(db_url, as_user, world, first_import):
    assert first_import["inserted"] == first_import["rows"] > 0 and first_import["updated"] == 0
    with as_user("tm") as tm:
        again = tm.post(f"/api/tours/{world['tour']}/ticket-sales", content=ticket_sales_csv(),
                        headers={"content-type": "text/csv"})
    assert again.status_code == 200, again.text
    assert again.json()["inserted"] == 0 and again.json()["updated"] == first_import["rows"]
    with psycopg.connect(db_url) as conn:
        assert conn.execute("SELECT count(*) FROM ticket_sales").fetchone()[0] == first_import["rows"]
        totals = dict(conn.execute("SELECT c.code, sum(t.sold) FROM ticket_sales t JOIN concerts c ON c.id = t.concert_id"
                                   " GROUP BY c.code").fetchall())
        jobs = conn.execute("SELECT id::text, status FROM jobs WHERE kind = 'radar_recompute'").fetchall()
    assert totals == {"ecou-cluj": 1200, "ecou-iasi": 702, "ecou-brasov": 400, "ecou-timisoara": 392}
    assert {j[0] for j in jobs} == {first_import["job_id"], again.json()["job_id"]}


def test_tc_tr_01_bad_csv_writes_nothing(db_url, as_user, world, first_import):
    bad = "concert_code,date,zone_code,sold\necou-iasi,2027-03-01,A,5\necou-iasi,2027-03-01,Z,5\nnu-exista,2027-03-01,A,1\n"
    with as_user("tm") as tm:
        resp = tm.post(f"/api/tours/{world['tour']}/ticket-sales", content=bad, headers={"content-type": "text/csv"})
    assert resp.status_code == 422
    assert [e["line"] for e in resp.json()["detail"]] == [3, 4]
    with psycopg.connect(db_url) as conn:
        assert conn.execute("SELECT count(*) FROM ticket_sales").fetchone()[0] == first_import["rows"]


def test_tc_tr_01_only_the_tour_manager_imports(as_user, world):
    for who in ("artist", "label", "crew"):
        with as_user(who) as c:
            assert c.post(f"/api/tours/{world['tour']}/ticket-sales", content="concert_code,date,zone_code,sold\n",
                          headers={"content-type": "text/csv"}).status_code == 403


def test_tc_tr_02_tour_radar_statuses(as_user, world, first_import):
    with as_user("tm") as tm:
        radar = tm.get(f"/api/tours/{world['tour']}/radar").json()
    iasi, brasov, timisoara = (_concert(radar, c) for c in ("ecou-iasi", "ecou-brasov", "ecou-timisoara"))
    assert [(c["radar_status"], c["pace"]["ratio"], c["pace"]["projected"]) for c in (iasi, brasov, timisoara)] == [
        ("green", 0.951, 856), ("red", 0.645, 645), ("green", 1.089, 800)]
    cluj = _concert(radar, "ecou-cluj")
    assert cluj["played"] and cluj["radar_status"] == "played" and cluj["pace"] is None
    assert [c["code"] for c in radar["concerts"]] == ["ecou-cluj", "ecou-iasi", "ecou-brasov", "ecou-timisoara"]
    assert brasov["break_even"] == 695 and brasov["break_even_alert"]["level"] == "red"
    assert iasi["break_even"] == 575 and iasi["break_even_alert"] is None


def test_tc_tr_05_city_panel_for_the_tour_manager(as_user, world, first_import):
    with as_user("tm") as tm:
        brasov = tm.get(f"/api/concerts/{world['concerts']['ecou-brasov']}/radar").json()
        timisoara = tm.get(f"/api/concerts/{world['concerts']['ecou-timisoara']}/radar").json()
    c = brasov["concert"]
    assert (c["pace"]["sold_pct"], c["pace"]["expected_pct"], c["break_even"]) == (0.4, 0.62, 695)
    text = c["break_even_alert"]["text"]
    assert "645" in text and "695" in text and "20 de zile" in text and "estimare" in text.lower()
    assert brasov["sales_by_day"][-1]["cumulative"] == 400
    assert {z["code"]: z["sold_pct"] for z in brasov["zones"]} == {"A": 0.4714, "B": 0.2667, "C": 0.2}
    assert {z["code"]: z["type_label"] for z in brasov["zones"]} == {"A": "în picioare", "B": "cu locuri", "C": "cu locuri"}
    assert brasov["proposals"] == []
    t = timisoara["concert"]
    assert t["break_even"] is None and t["break_even_alert"] is None
    assert t["cost_missing_message"] == "Adaugă costul total al concertului ca să vezi pragul"


def test_tc_tr_06_manual_cost(db_url, as_user, world, first_import):
    concert = world["concerts"]["ecou-timisoara"]
    try:
        with as_user("tm") as tm:
            resp = tm.patch(f"/api/concerts/{concert}/costs", json={"cost_total_ron": 70000})
        assert resp.status_code == 200, resp.text
        c = resp.json()["concert"]
        assert c["break_even"] == 649 and c["pace"]["projected"] == 800 and c["break_even_alert"] is None
        assert (c["cost_total_ron"], c["cost_source"]) == (70000.0, "manual")
        with as_user("tm") as tm:
            assert tm.patch(f"/api/concerts/{concert}/costs", json={"fees_pct": 1.5}).status_code == 422
            assert tm.patch(f"/api/concerts/{concert}/costs", json={}).status_code == 422
        with as_user("artist") as artist:
            assert artist.patch(f"/api/concerts/{concert}/costs", json={"cost_total_ron": 1}).status_code == 403
    finally:
        with psycopg.connect(db_url, autocommit=True) as conn:
            conn.execute("UPDATE concerts SET cost_total_ron = NULL, cost_source = NULL WHERE id = %s", (concert,))


@pytest.mark.parametrize("who", ["artist", "label"])
def test_tc_tr_07_artist_and_label_get_no_costs(db_url, as_user, world, first_import, who):
    with psycopg.connect(db_url, autocommit=True) as conn:
        approval = conn.execute(
            "INSERT INTO approvals (concert_id, kind, payload, proposed_by) VALUES (%s, 'setlist', '{}', 'agent')"
            " RETURNING id", (world["concerts"]["ecou-brasov"],)).fetchone()[0]
    with as_user(who) as c:
        tour = c.get(f"/api/tours/{world['tour']}/radar")
        panel = c.get(f"/api/concerts/{world['concerts']['ecou-brasov']}/radar")
        assert tour.status_code == panel.status_code == 200
        assert not COST_KEYS & set(_keys(tour.json())) and not COST_KEYS & set(_keys(panel.json()))
        assert _concert(tour.json(), "ecou-brasov")["radar_status"] == "red"  # the pace colour stays
        assert "break_even_alert" not in panel.json()["concert"]
        assert c.post(f"/api/concerts/{world['concerts']['ecou-brasov']}/proposals").status_code == 403
        assert c.post(f"/api/approvals/{approval}/decision", json={"decision": "approve"}).status_code == 403


def test_tc_rol_06_radar_without_costs(as_user, world, first_import):
    for who in ("artist", "label"):
        with as_user(who) as c:
            for path in (f"/api/tours/{world['tour']}/radar", f"/api/concerts/{world['concerts']['ecou-brasov']}/radar"):
                resp = c.get(path)
                assert resp.status_code == 200
                assert not COST_KEYS & set(_keys(resp.json())), path


def test_radar_access_for_other_roles(as_user, world):
    for who in ("crew", "foto"):
        with as_user(who) as c:
            assert c.get(f"/api/tours/{world['tour']}/radar").status_code == 403
    with as_user("tm") as tm:
        assert tm.get("/api/tours/00000000-0000-0000-0000-000000000000/radar").status_code == 404
        assert tm.get("/api/concerts/00000000-0000-0000-0000-000000000000/radar").status_code == 404

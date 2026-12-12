"""#45: POST /proposals → radar_proposals graph → approvals → decisions (T23 §4, TC-TR-14/16/18).

Demo data of D01 (tests/support/radar_data.py) with TODAY_OVERRIDE=2027-02-28; the live concert `ecou-demo`
has a ready teaser that promotes Brașov. The LLM is a scripted fake; logging in (#15) is the test header.
"""
import asyncio
import json
import socket
import threading
import time
from datetime import date
from pathlib import Path
from uuid import UUID

import httpx
import psycopg
import pytest
import uvicorn
from fastapi import Request
from jsonschema.validators import Draft202012Validator
from llm import FakeLLM, LLMUnavailable
from tourmind_common import jobs

from app.config import Settings
from app.main import create_app
from app.radar.access import current_user_id
from radar.proposals import run_radar_proposals
from tests.support.db import db_url  # noqa: F401  (fixture)
from tests.support.radar_data import seed_live_concert_and_teaser, seed_radar, seed_setlists, seed_zone_totals
from worker.handlers.radar import handle_radar_proposals

pytestmark = pytest.mark.integration

TODAY = date(2027, 2, 28)
ROOT = Path(__file__).resolve().parents[2]
POST_SCHEMA = json.loads((ROOT / "contracts/json/post_proposal.schema.json").read_text(encoding="utf-8"))
CAPTION = "Așa a sunat Bucureștiul la «Ecou». Brașov, pe 20 martie e rândul vostru. Bilete în bio."


@pytest.fixture(scope="module")
def world(db_url):
    with psycopg.connect(db_url, autocommit=True) as conn:
        ids = seed_radar(conn)
        seed_setlists(conn, ids)
        seed_live_concert_and_teaser(conn, ids)
        seed_zone_totals(conn, ids)
        return ids


@pytest.fixture(scope="module")
def api_url(db_url):
    app = create_app(Settings(database_url=db_url, today_override=TODAY))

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
def tm(api_url, world):
    with httpx.Client(base_url=api_url, timeout=10, headers={"x-test-user": str(world["users"]["tm"])}) as client:
        yield client


@pytest.fixture(scope="module")
def proposed(db_url, world, tm):
    """POST /proposals, then the worker runs the job with a fake LLM (setlist: unavailable → rules)."""
    resp = tm.post(f"/api/concerts/{world['concerts']['ecou-brasov']}/proposals")
    assert resp.status_code == 202, resp.text
    job_id = resp.json()["job_id"]
    llm = FakeLLM(LLMUnavailable("timeout"), {
        "target_concert_id": str(world["concerts"]["ecou-brasov"]), "source_concert_id": None, "teaser_render_id": None,
        "caption": CAPTION, "hashtags": ["#ArtistX", "#Ecou", "#Brasov"], "platforms": ["instagram_reels", "tiktok"],
        "proposed_at": "2027-03-02T19:00:00+02:00", "targeting_note": "Promovează în zona Brașov.", "note": None})
    with psycopg.connect(db_url, autocommit=True) as conn:
        assert jobs.run_once(conn, {"radar_proposals": lambda job: handle_radar_proposals(job, db_url, llm)})
        status, error = conn.execute("SELECT status, error FROM jobs WHERE id = %s", (job_id,)).fetchone()
        assert status == "done", error
        rows = conn.execute("SELECT kind, id::text, payload, ref_id, status FROM approvals WHERE concert_id = %s",
                            (world["concerts"]["ecou-brasov"],)).fetchall()
    return {kind: {"id": aid, "payload": payload, "ref_id": ref, "status": st} for kind, aid, payload, ref, st in rows}


def test_tc_tr_14_post_proposal(world, proposed):
    post = proposed["post"]
    payload = post["payload"]
    assert post["status"] == "proposed"
    assert list(Draft202012Validator(POST_SCHEMA).iter_errors(payload)) == []
    assert payload["teaser_render_id"] == str(world["teaser"]) == str(post["ref_id"])
    assert payload["source_concert_id"] == str(world["concerts"]["ecou-demo"])  # the teaser comes from ecou-demo
    assert payload["target_concert_id"] == str(world["concerts"]["ecou-brasov"])
    assert len(payload["caption"]) <= 150 and len(payload["hashtags"]) <= 5
    assert "Brașov" in payload["caption"] and "20 martie" in payload["caption"]
    assert payload["proposed_at"] == "2027-03-02T19:00:00+02:00"


def test_tc_tr_14_setlist_proposal_saved_too(proposed):
    payload = proposed["setlist"]["payload"]
    assert {(c["song"], c["from"], c["to"]) for c in payload["changes"]} == {("ecou", 9, 7), ("liniste", 7, 9)}
    assert payload["data_basis"] == "1 concert (Cluj, date demonstrative)"


def test_tc_tr_16_decisions(db_url, world, tm, proposed):
    brasov = world["concerts"]["ecou-brasov"]
    # approve the setlist → it becomes the planned setlist; the old order stays in the proposal
    resp = tm.post(f"/api/approvals/{proposed['setlist']['id']}/decision", json={"decision": "approve"})
    assert resp.status_code == 200, resp.text
    with psycopg.connect(db_url) as conn:
        planned = [r[0] for r in conn.execute(
            "SELECT s.ref FROM setlist sl JOIN songs s ON s.id = sl.song_id WHERE sl.concert_id = %s ORDER BY position",
            (brasov,)).fetchall()]
        encore = conn.execute("SELECT s.ref FROM setlist sl JOIN songs s ON s.id = sl.song_id"
                              " WHERE sl.concert_id = %s AND sl.is_encore", (brasov,)).fetchall()
        saved = conn.execute("SELECT status, payload FROM approvals WHERE id = %s", (proposed["setlist"]["id"],)).fetchone()
    assert planned == proposed["setlist"]["payload"]["setlist"] and encore == [("acasa",)]
    assert saved[0] == "approved" and saved[1]["previous_setlist"][6] == "liniste"
    assert tm.post(f"/api/approvals/{proposed['setlist']['id']}/decision",
                   json={"decision": "approve"}).status_code == 409  # decided once

    # edit the post text and approve → status 'edited', edited_payload; the teaser is approved, downloadable
    edited = {**proposed["post"]["payload"], "caption": "Brașov, pe 20 martie cântăm «Ecou» pentru voi. Bilete în bio."}
    resp = tm.post(f"/api/approvals/{proposed['post']['id']}/decision",
                   json={"decision": "edit", "edited_payload": edited})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["approval"]["status"] == "edited" and body["approval"]["edited_payload"]["caption"] == edited["caption"]
    assert body["teaser"]["status"] == "approved" and body["teaser"]["download_url"].startswith("http")
    with psycopg.connect(db_url) as conn:
        assert conn.execute("SELECT status, approved_by FROM renders WHERE id = %s",
                            (world["teaser"],)).fetchone() == ("approved", world["users"]["tm"])

    # a second round of proposals; rejecting without a reason is refused, with a reason it is saved
    with psycopg.connect(db_url, autocommit=True) as conn:
        state = run_radar_proposals(conn, brasov, today=TODAY, llm=None)
    second = state["approval_ids"]["post"]
    assert tm.post(f"/api/approvals/{second}/decision", json={"decision": "reject"}).status_code == 400
    assert tm.post(f"/api/approvals/{second}/decision", json={"decision": "reject", "comment": "  "}).status_code == 400
    resp = tm.post(f"/api/approvals/{second}/decision", json={"decision": "reject", "comment": "Prea devreme."})
    assert resp.status_code == 200 and resp.json()["approval"]["comment"] == "Prea devreme."


def test_edited_setlist_breaking_rules_gives_warnings_but_applies(db_url, world, tm):
    timisoara = world["concerts"]["ecou-timisoara"]
    with psycopg.connect(db_url, autocommit=True) as conn:
        state = run_radar_proposals(conn, timisoara, today=TODAY, llm=None)
    proposal_id = state["approval_ids"]["setlist"]
    payload = state["setlist"]["proposal"]
    order = list(payload["previous_setlist"])
    order[4], order[6] = order[6], order[4]  # ploaie, liniste, scrisoare: three slow songs in a row
    resp = tm.post(f"/api/approvals/{proposal_id}/decision",
                   json={"decision": "edit", "edited_payload": {**payload, "setlist": order}})
    assert resp.status_code == 200, resp.text
    assert any(w.startswith("Regula 4") for w in resp.json()["warnings"])
    assert resp.json()["setlist"] == order


def test_edit_validates_the_schema(world, tm, db_url):
    with psycopg.connect(db_url, autocommit=True) as conn:
        state = run_radar_proposals(conn, world["concerts"]["ecou-iasi"], today=TODAY, llm=None)
    post_id = state["approval_ids"]["post"]
    bad = {**state["post"]["proposal"], "caption": "x" * 151}
    assert tm.post(f"/api/approvals/{post_id}/decision", json={"decision": "edit", "edited_payload": bad}).status_code == 422
    assert tm.post(f"/api/approvals/{post_id}/decision", json={"decision": "edit"}).status_code == 422


def test_tc_tr_18_sold_out_gets_no_automatic_post(db_url, world):
    timisoara = world["concerts"]["ecou-timisoara"]
    with psycopg.connect(db_url) as conn:  # not autocommit: everything is rolled back
        conn.execute("INSERT INTO ticket_sales (concert_id, date, zone_id, sold, source) VALUES (%s, '2027-02-27', NULL,"
                     " 408, 'seed')", (timisoara,))  # 392 + 408 = 800 = capacity
        auto = run_radar_proposals(conn, timisoara, today=TODAY, trigger="auto", llm=None)
        manual = run_radar_proposals(conn, timisoara, today=TODAY, trigger="manual", llm=None)
        conn.rollback()
    assert auto["post"]["skipped"] == "sold out" and "post" not in auto["approval_ids"]
    assert "post" in manual["approval_ids"]  # the button stays available
    assert manual["post"]["proposal"]["note"] == "fără teaser"  # Timișoara has no teaser


def test_tc_tr_18_no_played_concert_setlist_inactive(db_url, world):
    with psycopg.connect(db_url) as conn:
        conn.execute("DELETE FROM reactions")
        state = run_radar_proposals(conn, world["concerts"]["ecou-iasi"], today=TODAY, llm=None)
        conn.rollback()
    assert state["setlist"]["status"] == "inactive" and state["setlist"]["message"] == "Primul concert nu are încă date"
    assert "setlist" not in state["approval_ids"] and "post" in state["approval_ids"]


def test_city_panel_has_the_setlist_with_scores_and_the_teaser_preview(api_url, world, tm, proposed):
    """#46 needs titles, tempo, encore and scores for the setlist card, and a URL to preview the teaser."""
    panel = tm.get(f"/api/concerts/{world['concerts']['ecou-iasi']}/radar").json()
    songs = {s["ref"]: s for s in panel["setlist"]}
    assert [s["position"] for s in panel["setlist"]] == list(range(1, 15))
    assert songs["liniste"]["title"] == "Liniște" and songs["liniste"]["tempo"] == "slow"
    assert songs["liniste"]["score"] == pytest.approx(0.29) and songs["liniste"]["n_concerts"] == 1
    assert songs["acasa"]["is_encore"] and not songs["foc"]["is_encore"]
    brasov = tm.get(f"/api/concerts/{world['concerts']['ecou-brasov']}/radar").json()
    post = next(p for p in brasov["proposals"] if p["kind"] == "post")
    assert post["teaser"]["id"] == str(world["teaser"]) and post["teaser"]["url"].startswith("http")
    with httpx.Client(base_url=api_url, headers={"x-test-user": str(world["users"]["label"])}) as label:
        stripped = label.get(f"/api/concerts/{world['concerts']['ecou-brasov']}/radar").json()
    assert stripped["setlist"][0]["ref"] == "inceput"  # no costs in it, so the label sees it too

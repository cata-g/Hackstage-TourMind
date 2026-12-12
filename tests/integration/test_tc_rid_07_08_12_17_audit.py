"""#36/#37 · TC-RID-07, 08, 12, 14, 17: `POST /api/concerts/{id}/rider-audits` → `rider_audit` (comparison, plan,
email) → `GET /api/rider-audits/{id}` → `PATCH /api/rider-emails/{id}`.

The 4 tour venues get their sheets from testdata/venues/ and the rider its 24 requirements from
expected/rider_items.json (until the seed, #14); the results must be those of expected/rider_{venue}.json.
"""
import json
from pathlib import Path

import httpx
import psycopg
import pytest
from jsonschema import Draft202012Validator
from llm import FakeLLM
from tourmind_common import jobs

from rider.normalize import normalize
from tests.support.api import api_url  # noqa: F401  (fixture)
from tests.support.db import db_url  # noqa: F401  (fixture)
from tests.support.radar_data import seed_radar
from tests.support.rider_data import expected_venue, seed_rider, seed_venue_sheets
from tests.support.session import member_headers
from worker.handlers.rider import rider_audit

pytestmark = pytest.mark.integration
ROOT = Path(__file__).resolve().parents[2]
CONCERT_VENUE = {"ecou-cluj": "hala-somes", "ecou-iasi": "sala-copou", "ecou-brasov": "arena-tampa",
                 "ecou-timisoara": "clubul-bega"}
PLOT_SCHEMA = json.loads((ROOT / "contracts" / "json" / "stage_plot.schema.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def world(db_url):
    with psycopg.connect(db_url, autocommit=True) as conn:
        ids = seed_radar(conn)
        venues = dict(conn.execute("SELECT c.code, c.venue_id FROM concerts c WHERE c.tour_id = %s", (ids["tour"],)))
        ids["venues"] = {CONCERT_VENUE[code]: str(v) for code, v in venues.items()}
        seed_venue_sheets(conn, ids["venues"])
        ids["rider"] = seed_rider(conn, ids["tour"])
        ids["headers"] = {role: member_headers(conn, ids["tour"], role)
                          for role in ("tour_manager", "artist", "crew", "label")}
        return ids


def _audit(db_url, api_url, world, monkeypatch, code, llm=None, **body):
    resp = httpx.post(f"{api_url}/api/concerts/{world['concerts'][code]}/rider-audits", json=body,
                      headers=world["headers"]["tour_manager"])
    assert resp.status_code == 202, resp.text
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setattr("worker.handlers.rider.llm_client", lambda: llm)  # no model: the email template
    with psycopg.connect(db_url, autocommit=True) as conn:
        assert jobs.run_once(conn, {"rider_audit": rider_audit})
    audits = httpx.get(f"{api_url}/api/concerts/{world['concerts'][code]}/rider-audits",
                       headers=world["headers"]["tour_manager"]).json()["audits"]
    return httpx.get(f"{api_url}/api/rider-audits/{audits[0]['id']}", headers=world["headers"]["tour_manager"]).json()


def _assert_expected(result, ref):
    exp = expected_venue(ref)
    assert result["status"] == "done" and result["counts"] == exp["counts"]
    non_green = {c["item_normalized"]: c for c in result["checks"] if c["status"] != "green"}
    assert set(non_green) == {x["item_normalized"] for x in exp["non_green"]}
    for x in exp["non_green"]:
        c = non_green[x["item_normalized"]]
        assert c["status"] == x["status"], c
        if "venue_qty" in x:
            assert c["venue_value"] == str(x["venue_qty"]) and c["qty"] == x["rider_qty"], c
        if "reason_contains" in x:
            assert x["reason_contains"] in c["reason"], c
        if "venue_item" in x:
            assert normalize(c["venue_value"].split(" × ")[0]) == x["venue_item"], c
    statuses = [c["status"] for c in result["checks"]]
    assert statuses == sorted(statuses, key=["red", "yellow", "green"].index)  # red first (21 §8)
    plot = result["stage_plot"]
    Draft202012Validator(PLOT_SCHEMA).validate(plot)
    assert sorted(e["id"] for e in plot["elements"] if e["status"] == "red") == sorted(exp["stage_plot"]["red"])
    assert sorted(e["id"] for e in plot["elements"] if e["status"] == "yellow") == sorted(exp["stage_plot"]["yellow"])
    check_ids = {c["id"] for c in result["checks"]}
    assert all(set(e["check_ids"]) <= check_ids for e in plot["elements"])


def test_tc_rid_07_12_cluj(db_url, api_url, world, monkeypatch):
    result = _audit(db_url, api_url, world, monkeypatch, "ecou-cluj")
    _assert_expected(result, "hala-somes")
    by_key = {c["item_normalized"]: c for c in result["checks"]}
    assert (by_key["32acee"]["venue_value"], by_key["wedge"]["venue_value"]) == ("2", "4")
    mon5 = next(e for e in result["stage_plot"]["elements"] if e["id"] == "mon5")
    assert mon5["check_ids"] == [by_key["wedge"]["id"]]  # TC-RID-13: the click on mon5 shows the monitors
    assert result["stage_plot"]["stage"] == {"width_m": 12.0, "depth_m": 7.0}


@pytest.mark.parametrize("code", ["ecou-iasi", "ecou-brasov", "ecou-timisoara"])
def test_tc_rid_08_12_the_other_venues(db_url, api_url, world, monkeypatch, code):
    _assert_expected(_audit(db_url, api_url, world, monkeypatch, code), CONCERT_VENUE[code])


def test_another_venue_for_the_same_concert(db_url, api_url, world, monkeypatch):
    """21 §7 `venue_id`: Tour Planner checks a venue before choosing it (24)."""
    result = _audit(db_url, api_url, world, monkeypatch, "ecou-cluj", venue_id=world["venues"]["arena-tampa"])
    assert result["venue"]["name"] == "Arena Tâmpa"
    _assert_expected(result, "arena-tampa")


def test_tc_rid_14_cluj_email_through_the_job(db_url, api_url, world, monkeypatch):
    llm = FakeLLM.recorded("rid_email_cluj")
    email = _audit(db_url, api_url, world, monkeypatch, "ecou-cluj", llm)["email"]
    assert email["to_email"] == "productie@exemplu.ro" and email["status"] == "draft"
    assert email["subject"] == "Artist X · Cluj-Napoca, 27.02.2027: confirmări tehnice"
    assert email["body"] == FakeLLM.recorded("rid_email_cluj").answers[0]["body"].strip()
    assert "20.02.2027" in email["body"] and "Shure KSM9" in email["body"]
    (call,) = llm.calls
    assert "tour_manager" in call["prompt"]  # the signature: the tour manager who started the audit


def test_tc_rid_14_without_a_model_the_template(db_url, api_url, world, monkeypatch):
    result = _audit(db_url, api_url, world, monkeypatch, "ecou-cluj")
    body = result["email"]["body"]
    for c in result["checks"]:
        if c["status"] in ("red", "yellow"):
            assert f"{c['qty']} × {c['label']}" in body
    assert body.startswith("Bună ziua, Mihai P.,") and "până la 20.02.2027" in body


def test_a_broken_model_client_does_not_fail_or_repeat_the_audit(db_url, api_url, world, monkeypatch):
    """A crash while writing the email (not just an invalid answer) → the template; the job succeeds once."""
    class Broken:
        def complete_json(self, *a, **kw):
            raise RuntimeError("boom")
    before = len(httpx.get(f"{api_url}/api/concerts/{world['concerts']['ecou-brasov']}/rider-audits",
                           headers=world["headers"]["tour_manager"]).json()["audits"])
    result = _audit(db_url, api_url, world, monkeypatch, "ecou-brasov", Broken())
    assert result["status"] == "done" and result["email"]["body"].startswith("Bună ziua")
    after = httpx.get(f"{api_url}/api/concerts/{world['concerts']['ecou-brasov']}/rider-audits",
                      headers=world["headers"]["tour_manager"]).json()["audits"]
    assert len(after) == before + 1


def test_patch_email_body_and_status(db_url, api_url, world, monkeypatch):
    email = _audit(db_url, api_url, world, monkeypatch, "ecou-iasi")["email"]
    url = f"{api_url}/api/rider-emails/{email['id']}"
    tm = world["headers"]["tour_manager"]
    edited = httpx.patch(url, json={"body": email["body"] + "\nP.S. Mulțumim!"}, headers=tm).json()
    assert edited["body"].endswith("P.S. Mulțumim!") and edited["status"] == "draft"
    assert httpx.patch(url, json={"status": "copied"}, headers=tm).json()["status"] == "copied"
    assert httpx.patch(url, json={"status": "opened_mailto"}, headers=tm).json()["status"] == "opened_mailto"
    assert httpx.patch(url, json={"status": "sent"}, headers=tm).status_code == 422  # never sent by the app
    assert httpx.patch(url, json={"to_email": "x@exemplu.ro"}, headers=tm).status_code == 422


def test_tc_rid_17_roles(api_url, world):
    audits = httpx.get(f"{api_url}/api/concerts/{world['concerts']['ecou-cluj']}/rider-audits",
                       headers=world["headers"]["crew"]).json()["audits"]
    url = f"{api_url}/api/rider-audits/{audits[-1]['id']}"
    assert httpx.get(url, headers=world["headers"]["crew"]).status_code == 200
    artist = httpx.get(url, headers=world["headers"]["artist"])
    assert artist.status_code == 200 and artist.json()["can_edit"] is False
    assert httpx.get(url, headers=world["headers"]["label"]).status_code == 403
    email = httpx.get(url, headers=world["headers"]["tour_manager"]).json()["email"]
    patch = f"{api_url}/api/rider-emails/{email['id']}"
    for role in ("crew", "artist", "label"):
        assert httpx.patch(patch, json={"status": "copied"}, headers=world["headers"][role]).status_code == 403
    start = f"{api_url}/api/concerts/{world['concerts']['ecou-cluj']}/rider-audits"
    assert httpx.post(start, json={}, headers=world["headers"]["crew"]).status_code == 403


def test_a_rider_not_extracted_cannot_be_audited(db_url, api_url, world):
    with psycopg.connect(db_url, autocommit=True) as conn:
        doc = conn.execute("INSERT INTO documents (tour_id, kind, title, visibility) VALUES (%s, 'rider', 'x.pdf',"
                           " 'team') RETURNING id", (world["tour"],)).fetchone()[0]
        failed = conn.execute("INSERT INTO riders (tour_id, document_id, version, status, error) VALUES"
                              " (%s, %s, 99, 'failed', 'scanned_pdf') RETURNING id", (world["tour"], doc)).fetchone()[0]
    resp = httpx.post(f"{api_url}/api/concerts/{world['concerts']['ecou-cluj']}/rider-audits",
                      json={"rider_id": str(failed)}, headers=world["headers"]["tour_manager"])
    assert resp.status_code == 409

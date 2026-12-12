"""#35 · TC-RID-01, 02, 05: the rider upload, `rider_extract` and `GET /api/riders/{id}` (21 §5.1, §7).

The PDF goes through the real API into MinIO (`documents`); the job runs in-process with `FakeLLM` (the recorded
answer), never the real model. Also: a rejected answer falls back to the rules, a new version supersedes the old
document, and the roles of 21 §2 (the label does not see the rider).
"""
import httpx
import psycopg
import pytest
from jsonschema import Draft202012Validator
from llm import FakeLLM
from tourmind_common import jobs

from rider.extract import requirements_schema
from tests.support.api import api_url  # noqa: F401  (fixture)
from tests.support.db import db_url  # noqa: F401  (fixture)
from tests.support.radar_data import seed_radar
from tests.support.rider_data import RIDER_PDF, SCANNED_PDF, mismatches
from tests.support.session import member_headers
from worker.handlers.rider import rider_extract

pytestmark = pytest.mark.integration
PDF = {"Content-Type": "application/pdf"}


@pytest.fixture(scope="module")
def world(db_url, minio_client):
    if not minio_client.bucket_exists("documents"):
        minio_client.make_bucket("documents")
    with psycopg.connect(db_url, autocommit=True) as conn:
        ids = seed_radar(conn)
        ids["headers"] = {role: member_headers(conn, ids["tour"], role)
                          for role in ("tour_manager", "artist", "crew", "label")}
        return ids


def _upload(api_url, world, pdf, role="tour_manager", name="rider_artistx_2027.pdf"):
    return httpx.post(f"{api_url}/api/tours/{world['tour']}/riders", params={"filename": name}, content=pdf,
                      headers={**PDF, **world["headers"][role]})


def _run(db_url, monkeypatch, llm):
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setattr("worker.handlers.rider.llm_client", lambda: llm)
    with psycopg.connect(db_url, autocommit=True) as conn:
        assert jobs.run_once(conn, {"rider_extract": rider_extract})


def _rider(api_url, world, rider_id, role="tour_manager"):
    return httpx.get(f"{api_url}/api/riders/{rider_id}", headers=world["headers"][role])


def test_tc_rid_01_02_upload_extract_and_read(db_url, api_url, world, monkeypatch, minio_client):
    resp = _upload(api_url, world, RIDER_PDF.read_bytes())
    assert resp.status_code == 202, resp.text
    body = resp.json()
    with psycopg.connect(db_url) as conn:
        kind, key, visibility = conn.execute("SELECT kind, storage_key, visibility FROM documents WHERE id = %s",
                                             (body["document_id"],)).fetchone()
        job = conn.execute("SELECT kind, payload FROM jobs WHERE id = %s", (body["job_id"],)).fetchone()
    assert (kind, visibility) == ("rider", "team") and "rider" not in key  # ids only in the key (02 §4)
    assert minio_client.stat_object("documents", key).size == RIDER_PDF.stat().st_size
    assert job == ("rider_extract", {"rider_id": body["rider_id"]})

    llm = FakeLLM.recorded("rid_extract_artistx")
    _run(db_url, monkeypatch, llm)
    assert llm.calls[0]["prompt_version"] == "rider_v1"
    assert Draft202012Validator(requirements_schema()).is_valid(FakeLLM.recorded("rid_extract_artistx").answers[0])

    rider = _rider(api_url, world, body["rider_id"]).json()
    assert rider["status"] == "done" and rider["extraction"]["source"] == "llm"
    assert rider["message"] == "Am extras canalele 1–16 din tabelul de pe pagina 3"
    assert mismatches(rider["items"]) == []
    pages = {i["item_normalized"]: i["source_page"] for i in rider["items"]}
    assert (pages["shureksm9"], pages["wedge"], pages["32acee"]) == (3, 4, 5)
    assert rider["document"]["url"]


def test_tc_rid_05_scanned_rider_is_refused_with_the_message(db_url, api_url, world, monkeypatch):
    rider_id = _upload(api_url, world, SCANNED_PDF.read_bytes(), name="rider_scanat.pdf").json()["rider_id"]
    llm = FakeLLM()
    _run(db_url, monkeypatch, llm)
    rider = _rider(api_url, world, rider_id).json()
    assert (rider["status"], rider["error"], rider["items"]) == ("failed", "scanned_pdf", [])
    assert rider["message"] == "Rider-ul pare scanat. Pentru moment funcționează doar PDF-uri generate din calculator."
    assert llm.calls == []


def test_answer_without_channel_7_is_retried_then_the_rules_take_over(db_url, api_url, world, monkeypatch):
    bad = FakeLLM.recorded("rid_extract_artistx").answers[0]
    next(r for r in bad["requirements"] if r["channel"] == "6-7").update(channel="6", qty=1)
    rider_id = _upload(api_url, world, RIDER_PDF.read_bytes()).json()["rider_id"]
    llm = FakeLLM(bad, bad)
    _run(db_url, monkeypatch, llm)
    assert len(llm.calls) == 2 and "lipsește canalul 7" in llm.calls[1]["prompt"]  # the retry names the problem
    rider = _rider(api_url, world, rider_id).json()
    assert rider["extraction"]["source"] == "rules" and mismatches(rider["items"]) == []


def test_without_a_model_the_rules_extract_the_rider(db_url, api_url, world, monkeypatch):
    rider_id = _upload(api_url, world, RIDER_PDF.read_bytes()).json()["rider_id"]
    _run(db_url, monkeypatch, FakeLLM.unavailable())
    rider = _rider(api_url, world, rider_id).json()
    assert rider["extraction"]["source"] == "rules" and mismatches(rider["items"]) == []


def test_new_version_supersedes_the_old_document(db_url, api_url, world):
    riders = httpx.get(f"{api_url}/api/tours/{world['tour']}/riders", headers=world["headers"]["crew"]).json()["riders"]
    versions = [r["version"] for r in riders]
    assert versions == sorted(versions, reverse=True) and len(versions) >= 2
    with psycopg.connect(db_url) as conn:
        open_docs = conn.execute("SELECT count(*) FROM documents WHERE kind = 'rider' AND superseded_by IS NULL"
                                 " AND tour_id = %s", (world["tour"],)).fetchone()[0]
    assert open_docs == 1  # 21 §10: the older versions stay in the history


def test_not_a_pdf_and_roles(api_url, world):
    assert _upload(api_url, world, b"hello").status_code == 422
    assert _upload(api_url, world, RIDER_PDF.read_bytes(), role="crew").status_code == 403
    rider_id = httpx.get(f"{api_url}/api/tours/{world['tour']}/riders",
                         headers=world["headers"]["tour_manager"]).json()["riders"][0]["id"]
    assert _rider(api_url, world, rider_id, "artist").status_code == 200
    assert _rider(api_url, world, rider_id, "crew").status_code == 200
    assert _rider(api_url, world, rider_id, "label").status_code == 403

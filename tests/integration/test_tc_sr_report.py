"""TC-SR-01, 02, 03, 04, 09, 13, 18 · SR-01, 02, 07, 08: the report JSON of Cluj (D04) and of a live concert (20 §4-§5).

The expected values come from date-de-test/D04 (Cluj) and from the live concert built row by row below.
"""
import hashlib
import uuid

import httpx
import psycopg
import pytest
from jsonschema.validators import Draft202012Validator
from psycopg.types.json import Jsonb
from tourmind_common import jobs

from reports.generate import generate, validator
from reports.template import NO_MATERIAL
from tests.support.api import api_url  # noqa: F401  (fixture)
from tests.support.db import db_url  # noqa: F401  (fixture)
from tests.support.report_data import ECOU_SECTIONS, cluj_world, confidence
from tests.support.session import member_headers
from worker.handlers.reports import report_generate

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def world(db_url):
    with psycopg.connect(db_url, autocommit=True) as conn:
        return cluj_world(conn)


def sections(world):
    """ecou.sections.json for Ecou; the other songs have no annotated sections in the tests."""
    return lambda song_id: ECOU_SECTIONS if str(song_id) == str(world["songs"]["ecou"]) else []


def report_json(conn, report_id) -> dict:
    return conn.execute("SELECT json FROM show_reports WHERE id = %s", (report_id,)).fetchone()[0]


@pytest.fixture(scope="module")
def cluj(db_url, world):
    with psycopg.connect(db_url, autocommit=True) as conn:
        return report_json(conn, generate(conn, str(world["concerts"]["ecou-cluj"]), sections_for=sections(world)))


def test_tc_sr_01_post_report_runs_job_and_get_matches_schema(db_url, api_url, world, monkeypatch):
    cluj, iasi = world["concerts"]["ecou-cluj"], world["concerts"]["ecou-iasi"]
    with psycopg.connect(db_url, autocommit=True) as conn:
        tm = member_headers(conn, world["tour"], "tour_manager")
    with httpx.Client(base_url=api_url, headers=tm) as client:
        r = client.post(f"/api/concerts/{cluj}/report")
        assert r.status_code == 202, r.text
        job_id = r.json()["job_id"]
        # a concert that has not happened yet: the button is inactive and the API agrees (20 §11)
        assert client.post(f"/api/concerts/{iasi}/report").status_code == 409

        monkeypatch.setenv("DATABASE_URL", db_url)
        monkeypatch.setattr("worker.handlers.reports.llm_client", lambda: None)  # never the real model here
        monkeypatch.setenv("MINIO_ENDPOINT", "http://127.0.0.1:9")  # no MinIO needed: no song has an analysis_key
        with psycopg.connect(db_url, autocommit=True) as conn:
            assert jobs.run_once(conn, {"report_generate": report_generate})
            assert conn.execute("SELECT kind, status, error FROM jobs WHERE id = %s", (job_id,)).fetchone() \
                == ("report_generate", "done", None)

        body = client.get(f"/api/concerts/{cluj}/report").json()
    assert body["report"] is not None and body["can_generate"] is True
    assert list(validator().iter_errors(body["report"]["data"])) == []
    assert body["report"]["data"]["concert"]["data_label"] == "demonstrativ"
    assert body["report"]["model"] == "template" and body["report"]["summary_text"]
    assert len(body["timeline"]) == 478


def test_tc_sr_02_figures(cluj):
    assert cluj["kpis"] == {"tickets_sold": 1200, "capacity": 1200, "participants": 186, "participants_pct": 15.5,
                            "clips": 412, "photos": 960, "synced_pct": 94.4, "coverage_pct": 79.9,
                            "mean_reaction": 0.62}
    assert cluj["concert"]["data_label"] == "demonstrativ"
    assert (cluj["concert"]["city"], cluj["concert"]["venue"], cluj["concert"]["date"]) \
        == ("Cluj-Napoca", "Hala Someș", "2027-02-27")


def test_tc_sr_03_moment_peaks_top_and_weakest(cluj):
    assert cluj["moment_of_night"] == {"song": "Ecou", "section": "chorus", "t": 2710, "reaction": 0.96}
    assert [(p["song"], p["t"], p["reaction"], p["n_sources"]) for p in cluj["peaks"]] \
        == [("Ecou", 2710, 0.96, 20), ("Acasă", 4680, 0.95, 18), ("Foc", 2430, 0.92, 16)]
    assert cluj["top"] == ["Acasă", "Ecou", "Foc"]
    assert cluj["weakest"] == ["Liniște", "Scrisoare"] and cluj["weakest_consecutive"] is True
    means = {s["title"]: s["mean"] for s in cluj["songs"]}
    assert (means["Acasă"], means["Ecou"], means["Foc"], means["Liniște"], means["Scrisoare"]) \
        == (0.90, 0.88, 0.81, 0.29, 0.33)
    assert [s["position"] for s in cluj["songs"]] == list(range(1, 15)) and not any(s["insufficient"]
                                                                                    for s in cluj["songs"])


def test_tc_sr_04_team_issues_in_time_order(cluj):
    assert cluj["issues"] == [
        {"time": "15:40", "severity": "major", "text": "Al treilea circuit de 32 A adus de sală abia la 15:40"},
        {"time": "16:42", "severity": "minor", "text": "Monitorul 3 a pocnit la soundcheck, schimbat"}]


def _timeline_checksum(conn, concert):
    return conn.execute("SELECT md5(string_agg(t::text || ':' || coalesce(reaction::text, '-') || ':' || n_sources"
                        " || ':' || confidence, ',' ORDER BY t)) FROM reaction_timeline WHERE concert_id = %s",
                        (concert,)).fetchone()[0]


def test_tc_sr_09_regenerate_keeps_the_curve_and_replaces_the_report(db_url, api_url, world):
    cluj = world["concerts"]["ecou-cluj"]
    with psycopg.connect(db_url, autocommit=True) as conn:
        before = _timeline_checksum(conn, cluj)
        first = generate(conn, str(cluj), sections_for=sections(world))
        second = generate(conn, str(cluj), sections_for=sections(world))
        assert _timeline_checksum(conn, cluj) == before
        artist = member_headers(conn, world["tour"], "artist")
    body = httpx.get(f"{api_url}/api/concerts/{cluj}/report", headers=artist).json()
    assert first != second and body["report"]["id"] == second
    assert body["can_generate"] is False  # only the tour manager generates


# ---------------------------------------------------------------- live concert (TC-SR-13) and no material (TC-SR-18)

def _new_concert(conn, world, code, *, label="real", demo_stats=None):
    cluj = world["concerts"]["ecou-cluj"]
    return conn.execute(
        "INSERT INTO concerts (tour_id, venue_id, code, date, stage_time_local, status, data_label, demo_stats)"
        " SELECT tour_id, venue_id, %s, '2026-12-12', '20:00', 'done', %s, %s FROM concerts WHERE id = %s"
        " RETURNING id", (code, label, Jsonb(demo_stats) if demo_stats else None, cluj)).fetchone()[0]


def _performed(conn, concert, world, refs_and_spans):
    for position, (ref, start, end) in enumerate(refs_and_spans, start=1):
        conn.execute("INSERT INTO setlist_performed (concert_id, position, song_id, start_t, end_t, source)"
                     " VALUES (%s, %s, %s, %s, %s, 'manual')", (concert, position, world["songs"][ref], start, end))


def _fan(conn, concert, consent=True):
    return conn.execute(
        "INSERT INTO fans (concert_id, token_hash, consent_processing_at, consent_promo, consent_version)"
        " VALUES (%s, %s, now(), %s, 'v1') RETURNING id",
        (concert, hashlib.sha256(uuid.uuid4().bytes).hexdigest(), consent)).fetchone()[0]


def _media(conn, concert, *, fan=None, source="fan", type_="video", status="placed", offset=None, song=None,
           duration=None, windows=0):
    media = conn.execute(
        "INSERT INTO media (concert_id, fan_id, source, type, storage_key, sha256, mime, size_bytes, status,"
        " consent_promo, song_id, concert_offset_s, duration_s, sync_method, sync_confidence)"
        " VALUES (%s, %s, %s, %s, %s, %s, 'video/mp4', 1, %s, true, %s, %s, %s, %s, %s) RETURNING id",
        (concert, fan, source, type_, f"raw/{uuid.uuid4()}", uuid.uuid4().hex, status, song, offset, duration,
         "audio_song" if status == "placed" else None, 0.9 if status == "placed" else None)).fetchone()[0]
    for k in range(windows):  # 2 s analysis windows from `offset`
        conn.execute("INSERT INTO media_windows (media_id, concert_id, t0, t1, concert_t0, crowd_volume)"
                     " VALUES (%s, %s, %s, %s, %s, 0.7)", (media, concert, 2 * k, 2 * k + 2, offset + 2 * k))
    return media


def test_tc_sr_13_live_figures_come_from_media(db_url, world):
    """5 fans: 4 with a placed clip in Ecou, one of them also a duplicate of it; one with an unplaced clip and a
    photo; plus a photographer's placed clip. demo_stats is set on purpose: a real concert must ignore it.
    -> 5 participants, 6 clips (no duplicate), 5 placed (83.3 %), 1 photo."""
    with psycopg.connect(db_url, autocommit=True) as conn:
        live = _new_concert(conn, world, "ecou-demo-sr13", demo_stats={"participants": 999, "clips": 999,
                                                                       "photos": 999, "clips_placed": 999})
        _performed(conn, live, world, [("ecou", 0, 270), ("acasa", 330, 630)])
        ecou = world["songs"]["ecou"]
        fans = [_fan(conn, live) for _ in range(5)]
        for fan in fans[:4]:
            _media(conn, live, fan=fan, offset=40, song=ecou, duration=30, windows=15)
        _media(conn, live, fan=fans[0], status="duplicate")
        _media(conn, live, fan=fans[4], status="unplaced")
        _media(conn, live, fan=fans[4], type_="photo", status="placed", offset=60, song=ecou)
        _media(conn, live, source="pro", offset=50, song=ecou, duration=20, windows=10)

        data = report_json(conn, generate(conn, str(live), sections_for=sections(world)))
        recomputed = conn.execute("SELECT count(*) FROM reactions WHERE concert_id = %s", (live,)).fetchone()[0]
    assert data["concert"]["data_label"] == "real"
    k = data["kpis"]
    assert (k["participants"], k["clips"], k["photos"], k["synced_pct"]) == (5, 6, 1, 83.3)
    assert k["participants_pct"] is None and k["tickets_sold"] is None  # no ticket sales imported for it
    assert recomputed == 2  # reactions older than the media were recomputed before aggregating (20 §5 step 2)


def test_tc_sr_18_concert_without_material(db_url, world):
    with psycopg.connect(db_url, autocommit=True) as conn:
        empty = _new_concert(conn, world, "test-fara-materiale")
        _performed(conn, empty, world, [("inceput", 0, 250), ("ecou", 300, 570)])
        conn.execute("INSERT INTO show_issues (concert_id, text, severity, created_at)"
                     " VALUES (%s, 'Întârziere la get-in', 'minor', '2026-12-12 14:05+02')", (empty,))
        report_id = generate(conn, str(empty), sections_for=sections(world))
        data = report_json(conn, report_id)
        summary = conn.execute("SELECT summary_text FROM show_reports WHERE id = %s", (report_id,)).fetchone()[0]
    assert list(validator().iter_errors(data)) == []
    assert [(s["title"], s["insufficient"], s["mean"]) for s in data["songs"]] == [("Început", True, None),
                                                                                    ("Ecou", True, None)]
    assert data["issues"] == [{"time": "14:05", "severity": "minor", "text": "Întârziere la get-in"}]
    assert (data["peaks"], data["moment_of_night"], data["top"], data["weakest"]) == ([], None, [], [])
    assert data["kpis"]["capacity"] == 1200 and data["kpis"]["clips"] == 0 and data["kpis"]["mean_reaction"] is None
    assert NO_MATERIAL in summary


def test_cluj_curve_matches_d04_control_values(db_url, world):
    """D04 §4, so a wrong test seed cannot make the report tests pass for the wrong reason."""
    with psycopg.connect(db_url, autocommit=True) as conn:
        rows = conn.execute("SELECT n_sources, confidence FROM reaction_timeline WHERE concert_id = %s",
                            (world["concerts"]["ecou-cluj"],)).fetchall()
    assert len(rows) == 478 and sum(n >= 1 for n, _ in rows) == 382
    counts = {c: sum(1 for _, x in rows if x == c) for c in ("high", "medium", "low", "none")}
    assert counts == {"high": 270, "medium": 26, "low": 86, "none": 96}
    assert all(confidence(n) == c for n, c in rows)

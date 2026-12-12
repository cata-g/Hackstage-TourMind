"""TC-DAT-01 · DAT-01: on an empty database the migrations create exactly the schema from 02 §3."""
import os
import sys
from pathlib import Path
from urllib.parse import urlparse, urlunparse

import psycopg
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from migrate import migrate  # noqa: E402

pytestmark = pytest.mark.integration

TEST_DB = "tourmind_tc_dat_01"

# 02 §3, table -> {column: NOT NULL}. Columns marked * in 02 are True; created_at is on every table.
R, N = True, False
EXPECTED = {
    "users": {"id": R, "email": R, "name": R, "password_hash": R},
    "tours": {"id": R, "name": R, "artist_name": R, "artist_tone": N, "aftermovie_song_id": N,
              "artist_approval_required": R, "overlay_key": N, "lut_key": N, "intro_key": N, "outro_key": N,
              "poster_template_key": N},
    "tour_members": {"tour_id": R, "user_id": R, "role": R},
    "venues": {"id": R, "name": R, "city": R, "address": N, "lat": N, "lon": N, "capacity_total": R,
               "stage_width_m": N, "stage_depth_m": N, "power_32a_circuits": N, "rent_price_ron": N,
               "prep_hours": N, "rules_text": N, "layout_svg_key": N, "production_contact_name": N,
               "production_contact_email": N, "production_contact_phone": N, "language": R, "data_label": R},
    "venue_equipment": {"id": R, "venue_id": R, "category": R, "item": R, "item_normalized": R, "qty": R,
                        "spec": N, "notes": N},
    "venue_zones": {"id": R, "venue_id": R, "code": R, "name": R, "type": R, "capacity": R, "geometry": R},
    "concerts": {"id": R, "tour_id": R, "venue_id": R, "code": R, "date": R, "stage_time_local": R,
                 "timezone": R, "stage_start_utc": N, "status": R, "uploads_open": R, "ticket_price_ron": N,
                 "fees_pct": N, "cost_total_ron": N, "cost_source": N, "demo_stats": N, "data_label": R},
    "songs": {"id": R, "tour_id": R, "ref": R, "title": R, "duration_s": R, "tempo": R, "is_title_track": R,
              "bpm": N, "reference_audio_key": N, "analysis_key": N, "sections_source": N},
    "setlist": {"concert_id": R, "position": R, "song_id": R, "is_encore": R},
    "setlist_performed": {"concert_id": R, "position": R, "song_id": R, "start_t": N, "end_t": N, "source": R},
    "fans": {"id": R, "concert_id": R, "token_hash": R, "email": N, "consent_processing_at": R,
             "consent_promo": R, "consent_promo_at": N, "consent_version": R},
    "media": {"id": R, "concert_id": R, "fan_id": N, "user_id": N, "source": R, "type": R, "storage_key": R,
              "proxy_key": N, "audio_key": N, "thumbs_prefix": N, "embeddings_key": N, "sha256": R,
              "duplicate_of": N, "mime": R, "size_bytes": R, "original_filename": N, "captured_at": N,
              "captured_at_source": N, "device_model": N, "duration_s": N, "width": N, "height": N, "fps": N,
              "rotation": N, "status": R, "error": N, "song_id": N, "offset_in_song_s": N,
              "concert_offset_s": N, "sync_method": N, "sync_confidence": N, "consent_promo": R, "hidden": R,
              "analyzed_at": N, "meta": N},
    "media_windows": {"id": R, "media_id": R, "concert_id": R, "t0": R, "t1": R, "concert_t0": N, "song_id": N,
                      "section": N, "crowd_volume": N, "singing": N, "motion": N, "blur": N, "shake": N,
                      "exposure": N, "quality": N, "shot_type": N, "shot_conf": N, "faces": N},
    "reaction_timeline": {"concert_id": R, "t": R, "song_id": N, "reaction": N, "volume": N, "singing": N,
                          "density": N, "motion": N, "n_sources": R, "confidence": R},
    "reactions": {"concert_id": R, "song_id": R, "mean": N, "peak": N, "t_peak": N, "n_clips": R, "n_users": R,
                  "insufficient": R},
    "edl": {"id": R, "concert_id": R, "mode": R, "kind": R, "fan_id": N, "target_concert_id": N, "json": R,
            "model": N, "prompt_version": N, "fallback_used": R, "validation": N},
    "renders": {"id": R, "concert_id": R, "edl_id": N, "fan_id": N, "kind": R, "target_concert_id": N,
                "storage_key": N, "thumbnail_key": N, "width": N, "height": N, "duration_s": N, "status": R,
                "approved_by": N, "approved_at": N, "error": N},
    "jobs": {"id": R, "kind": R, "concert_id": N, "payload": R, "status": R, "attempts": R, "error": N,
             "started_at": N, "finished_at": N},
    "ticket_sales": {"id": R, "concert_id": R, "date": R, "zone_id": N, "sold": R, "source": R},
    "sales_curve": {"days_before": R, "expected_share": R},
    "riders": {"id": R, "tour_id": R, "document_id": R, "version": R, "status": R, "extraction": N, "error": N},
    "rider_items": {"id": R, "rider_id": R, "category": R, "item": R, "item_normalized": R, "qty": R,
                    "channel": N, "spec": N, "brought_by_band": R, "notes": N, "source_page": N, "raw_text": N},
    "rider_audits": {"id": R, "rider_id": R, "concert_id": R, "venue_id": R, "status": R, "counts": N,
                     "stage_plot": N, "error": N},
    "rider_checks": {"id": R, "audit_id": R, "rider_item_id": N, "requirement_label": R, "status": R,
                     "venue_value": N, "reason": R, "resolved_at": N, "resolved_note": N},
    "rider_emails": {"id": R, "audit_id": R, "to_email": N, "subject": R, "body": R, "status": R},
    "documents": {"id": R, "tour_id": R, "concert_id": N, "venue_id": N, "kind": R, "title": R,
                  "storage_key": N, "mime": N, "visibility": R, "version": R, "superseded_by": N,
                  "indexed_at": N},
    "doc_chunks": {"id": R, "document_id": R, "page": N, "section": N, "text": R, "embedding": R},
    "day_sheets": {"concert_id": R, "items": R, "hotel": N, "contacts": N, "share_token": N, "document_id": N,
                   "updated_at": R},
    "copilot_messages": {"id": R, "concert_id": R, "user_id": R, "question": R, "answer": R, "latency_ms": N},
    "show_issues": {"id": R, "concert_id": R, "reported_by": N, "text": R, "severity": R},
    "show_reports": {"id": R, "concert_id": R, "json": R, "summary_text": N, "model": N, "data_label": R},
    "approvals": {"id": R, "concert_id": R, "kind": R, "ref_id": N, "payload": R, "status": R,
                  "edited_payload": N, "comment": N, "proposed_by": R, "decided_by": N, "decided_at": N},
    "city_profiles": {"id": R, "city": R, "population": N, "population_source": N, "audience_notes": N,
                      "promo_methods": N, "neighbors": N, "data_label": R},
    "budget_lines": {"id": R, "concert_id": R, "category": R, "label": R, "qty": R, "unit_cost_ron": R,
                     "amount_ron": N, "notes": N},
    "team_roster": {"id": R, "tour_id": R, "name": R, "role_label": R, "phone": N, "email": N,
                    "day_rate_ron": N, "availability_notes": N, "backup_name": N, "visibility": R},
}
for cols in EXPECTED.values():
    cols["created_at"] = R


def _url_for(dbname: str) -> str:
    url = urlparse(os.environ.get("DATABASE_URL", "postgresql://tourmind:tourmind@localhost:5432/tourmind"))
    return urlunparse(url._replace(path=f"/{dbname}"))


@pytest.fixture(scope="module")
def empty_db():
    admin_url = _url_for("postgres")
    with psycopg.connect(admin_url, autocommit=True) as conn:
        conn.execute(f"DROP DATABASE IF EXISTS {TEST_DB} WITH (FORCE)")
        conn.execute(f"CREATE DATABASE {TEST_DB}")
    yield _url_for(TEST_DB)
    with psycopg.connect(admin_url, autocommit=True) as conn:
        conn.execute(f"DROP DATABASE IF EXISTS {TEST_DB} WITH (FORCE)")


@pytest.fixture(scope="module")
def migrated(empty_db):
    applied = migrate(empty_db)
    assert applied == ["0001_init", "0002_rider_extraction"]
    return empty_db


def _schema(url: str) -> dict:
    with psycopg.connect(url) as conn:
        rows = conn.execute(
            "SELECT table_name, column_name, is_nullable FROM information_schema.columns"
            " WHERE table_schema = 'public' AND table_name <> 'schema_migrations'"
        ).fetchall()
    schema: dict = {}
    for table, column, nullable in rows:
        schema.setdefault(table, {})[column] = nullable == "NO"
    return schema


def test_tc_dat_01_tables_match_02(migrated):
    assert sorted(_schema(migrated)) == sorted(EXPECTED)


@pytest.mark.parametrize("table", sorted(EXPECTED))
def test_tc_dat_01_columns_and_not_null_match_02(migrated, table):
    assert _schema(migrated)[table] == EXPECTED[table]


def test_tc_dat_01_migrate_twice_is_noop(migrated):
    before = _schema(migrated)
    assert migrate(migrated) == []
    assert _schema(migrated) == before


def test_tc_dat_01_extensions(migrated):
    with psycopg.connect(migrated) as conn:
        names = {r[0] for r in conn.execute("SELECT extname FROM pg_extension")}
    assert {"vector", "pgcrypto", "unaccent"} <= names


def test_tc_dat_01_fan_rows_cascade(migrated):
    """Fan deletion is real (02 §2): media, windows, edl and renders go with the fan."""
    with psycopg.connect(migrated) as conn:
        rules = dict(conn.execute(
            "SELECT tc.table_name || '.' || kcu.column_name, rc.delete_rule"
            " FROM information_schema.referential_constraints rc"
            " JOIN information_schema.table_constraints tc ON tc.constraint_name = rc.constraint_name"
            " JOIN information_schema.key_column_usage kcu ON kcu.constraint_name = rc.constraint_name"
        ).fetchall())
    for fk in ("media.fan_id", "media_windows.media_id", "edl.fan_id", "renders.fan_id", "doc_chunks.document_id"):
        assert rules[fk] == "CASCADE", fk

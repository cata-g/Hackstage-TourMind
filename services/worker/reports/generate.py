"""Job `report_generate` (20 §5, #32): aggregates the report JSON, checks it against the contract, stores it.

1. Real concerts whose reactions are older than their last placed media get them recomputed (10 §10); demonstrative
   concerts keep the reactions of the seed and their figures come from `concerts.demo_stats` (02 §5.6).
2. The JSON (contracts/json/show_report.schema.json) is built by code from the database, never by the LLM.
3. The summary is written from the JSON (`summarize`; the fixed template until #33 brings the LLM).
4. A new row in `show_reports`; the newest one is the report shown, older ones stay as history.
"""
from __future__ import annotations

import json
import logging
import os
from functools import lru_cache
from pathlib import Path
from typing import Callable

import psycopg
from jsonschema.validators import Draft202012Validator
from psycopg.types.json import Jsonb

from reports import aggregate as agg
from reports.template import template_summary

log = logging.getLogger("worker.reports")

Summarize = Callable[[dict], tuple[str, str]]  # report JSON -> (summary text, what wrote it)
SectionsFor = Callable[[str], list[dict]]       # song id -> sections of its analysis (02 §5.5)


def _contracts_dir() -> Path:
    if os.environ.get("CONTRACTS_DIR"):
        return Path(os.environ["CONTRACTS_DIR"])
    return Path(__file__).resolve().parents[3] / "contracts"


@lru_cache
def validator() -> Draft202012Validator:
    schema = json.loads((_contracts_dir() / "json" / "show_report.schema.json").read_text(encoding="utf-8"))
    return Draft202012Validator(schema, format_checker=Draft202012Validator.FORMAT_CHECKER)


def template(report: dict) -> tuple[str, str]:
    return template_summary(report), "template"


def minio_sections(conn: psycopg.Connection) -> SectionsFor:
    """Sections from the song's analysis JSON in MinIO. Without it the moment of the night has no section,
    the report is still generated."""
    from minio.error import S3Error
    from tourmind_common.storage import client_from_env

    def sections_for(song_id: str) -> list[dict]:
        row = conn.execute("SELECT analysis_key FROM songs WHERE id = %s", (song_id,)).fetchone()
        if not row or not row[0]:
            return []
        try:
            resp = client_from_env().get_object("reference", row[0])
            try:
                return json.loads(resp.read()).get("sections", [])
            finally:
                resp.close()
                resp.release_conn()
        except (S3Error, OSError, ValueError) as exc:
            log.warning(json.dumps({"event": "report_sections_unavailable", "song_id": song_id, "error": str(exc)}))
            return []
    return sections_for


# ---------------------------------------------------------------- data

_CONCERT = """
SELECT c.id, v.city, v.name, c.date, c.data_label, c.status, c.demo_stats, v.capacity_total
FROM concerts c JOIN venues v ON v.id = c.venue_id WHERE c.id = %s
"""

# fan uploads only for participants; duplicates are the same file twice
_MEDIA = """
SELECT count(DISTINCT fan_id) FILTER (WHERE source = 'fan' AND status <> 'duplicate'),
       count(*) FILTER (WHERE type = 'video' AND status <> 'duplicate'),
       count(*) FILTER (WHERE type = 'photo' AND status <> 'duplicate'),
       count(*) FILTER (WHERE type = 'video' AND status = 'placed')
FROM media WHERE concert_id = %s
"""

_SONGS = """
SELECT sp.song_id::text, sp.position, s.title, sp.start_t, sp.end_t, r.mean, r.peak, r.t_peak,
       coalesce(r.n_clips, 0), coalesce(r.n_users, 0), coalesce(r.insufficient, true)
FROM setlist_performed sp
JOIN songs s ON s.id = sp.song_id
LEFT JOIN reactions r ON r.concert_id = sp.concert_id AND r.song_id = sp.song_id
WHERE sp.concert_id = %s ORDER BY sp.position
"""

_REACTIONS_STALE = """
SELECT (SELECT max(coalesce(analyzed_at, created_at)) FROM media WHERE concert_id = %(c)s AND status = 'placed')
     > coalesce((SELECT min(created_at) FROM reactions WHERE concert_id = %(c)s), '-infinity'::timestamptz)
"""


def _float(x) -> float | None:
    return None if x is None else float(x)


def refresh_reactions(conn: psycopg.Connection, concert_id: str, data_label: str) -> bool:
    """Step 2 of 20 §5. Returns whether the reactions were recomputed."""
    if data_label != "real" or not conn.execute(_REACTIONS_STALE, {"c": concert_id}).fetchone()[0]:
        return False
    from worker.handlers.reactions import recompute
    recompute(conn, concert_id)
    return True


def kpis(conn: psycopg.Connection, concert_id: str, data_label: str, demo_stats: dict | None, capacity: int,
         windows: list[agg.Window], songs: list[agg.Song]) -> dict:
    tickets = conn.execute("SELECT sum(sold) FROM ticket_sales WHERE concert_id = %s", (concert_id,)).fetchone()[0]
    tickets = None if tickets is None else int(tickets)
    if data_label == "demonstrativ" and demo_stats:
        participants, clips = demo_stats.get("participants") or 0, demo_stats.get("clips") or 0
        photos, placed = demo_stats.get("photos") or 0, demo_stats.get("clips_placed") or 0
    else:
        participants, clips, photos, placed = conn.execute(_MEDIA, (concert_id,)).fetchone()
    return {"tickets_sold": tickets, "capacity": capacity, "participants": participants,
            "participants_pct": agg.pct(participants, tickets), "clips": clips, "photos": photos,
            "synced_pct": agg.pct(placed, clips), "coverage_pct": agg.coverage_pct(windows),
            "mean_reaction": agg.mean_reaction(songs)}


def build_report(conn: psycopg.Connection, concert_id: str, sections_for: SectionsFor | None = None) -> dict:
    row = conn.execute(_CONCERT, (concert_id,)).fetchone()
    if row is None:
        raise ValueError(f"concert {concert_id} not found")
    cid, city, venue, day, data_label, _status, demo_stats, capacity = row
    refresh_reactions(conn, concert_id, data_label)

    songs = [agg.Song(sid, pos, title, _float(start), _float(end), _float(mean), _float(peak), _float(tp),
                      n_clips, n_users, insufficient)
             for sid, pos, title, start, end, mean, peak, tp, n_clips, n_users, insufficient
             in conn.execute(_SONGS, (concert_id,)).fetchall()]
    windows = [agg.Window(float(t), sid, _float(reaction), n) for t, sid, reaction, n in conn.execute(
        "SELECT t, song_id::text, reaction, n_sources FROM reaction_timeline WHERE concert_id = %s ORDER BY t",
        (concert_id,)).fetchall()]
    issues = [{"time": hhmm, "severity": severity, "text": text} for hhmm, severity, text in conn.execute(
        "SELECT to_char(i.created_at AT TIME ZONE c.timezone, 'HH24:MI'), i.severity, i.text"
        " FROM show_issues i JOIN concerts c ON c.id = i.concert_id WHERE i.concert_id = %s ORDER BY i.created_at",
        (concert_id,)).fetchall()]

    peaks = agg.find_peaks(windows, {s.song_id: s.title for s in songs})
    top, weakest, consecutive = agg.ranking(songs)
    return {
        "concert": {"id": str(cid), "city": city, "venue": venue, "date": day.isoformat(), "data_label": data_label},
        "kpis": kpis(conn, concert_id, data_label, demo_stats, capacity, windows, songs),
        "songs": agg.song_rows(songs),
        "peaks": peaks,
        "moment_of_night": agg.moment_of_night(peaks, songs, sections_for or minio_sections(conn)),
        "top": top, "weakest": weakest, "weakest_consecutive": consecutive,
        "issues": issues,
    }


def generate(conn: psycopg.Connection, concert_id: str, *, sections_for: SectionsFor | None = None,
             summarize: Summarize | None = None) -> str:
    """Builds, checks and stores the report; returns the `show_reports` id."""
    report = build_report(conn, concert_id, sections_for)
    errors = sorted(validator().iter_errors(report), key=lambda e: list(e.path))
    if errors:
        raise ValueError("show report does not match the contract: "
                         + "; ".join(f"{'/'.join(map(str, e.path))}: {e.message}" for e in errors))
    text, model = (summarize or template)(report)
    report_id = conn.execute(
        "INSERT INTO show_reports (concert_id, json, summary_text, model, data_label) VALUES (%s, %s, %s, %s, %s)"
        " RETURNING id", (concert_id, Jsonb(report), text, model, report["concert"]["data_label"])).fetchone()[0]
    log.info(json.dumps({"event": "report_generated", "concert_id": concert_id, "report_id": str(report_id),
                         "model": model}))
    return str(report_id)

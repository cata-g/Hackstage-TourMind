"""Show Report demo data from date-de-test/D04: the Cluj timeline, song reactions, figures and team issues.

Until `make seed` (#14) loads testdata/seed/, the report tests insert it themselves on top of `radar_data`.
`cluj_timeline` is the deterministic generator of D04 §3; its control values (D04 §4) are asserted by the tests:
478 windows, 382 with a source (coverage 79.9 %), confidence high 270 · medium 26 · low 86 · none 96.
"""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

import psycopg
from psycopg.types.json import Jsonb

# D04 §1: ref, start_t, end_t, mean, peak, t_peak, n_users, n_clips
CLUJ = [
    ("inceput", 15, 265, 0.52, 0.66, 140, 14, 18), ("drumul", 340, 565, 0.61, 0.74, 450, 16, 21),
    ("neon", 650, 860, 0.74, 0.85, 740, 22, 29), ("ploaie", 970, 1230, 0.38, 0.52, 1130, 8, 10),
    ("fara-harta", 1300, 1535, 0.57, 0.70, 1410, 15, 19), ("scrisoare", 1655, 1935, 0.33, 0.45, 1820, 6, 7),
    ("liniste", 1995, 2240, 0.29, 0.41, 2150, 3, 4), ("foc", 2335, 2535, 0.81, 0.92, 2430, 27, 38),
    ("ecou", 2670, 2940, 0.88, 0.96, 2710, 33, 46), ("oras", 3030, 3260, 0.66, 0.79, 3140, 19, 25),
    ("valuri", 3340, 3580, 0.59, 0.72, 3460, 14, 18), ("doi", 3680, 3895, 0.71, 0.83, 3790, 21, 28),
    ("ultimul-tren", 3980, 4235, 0.64, 0.77, 4120, 17, 22), ("acasa", 4475, 4775, 0.90, 0.95, 4680, 30, 41),
]
CLUJ_END_T = 4775
DEMO_STATS = {"participants": 186, "clips": 412, "photos": 960, "clips_placed": 389}  # D04 §2 `kpis`
ISSUES = [("15:40", "major", "Al treilea circuit de 32 A adus de sală abia la 15:40"),  # D04 §2
          ("16:42", "minor", "Monitorul 3 a pocnit la soundcheck, schimbat")]
# the start of testdata/reference/ecou.sections.json as given by 02 §5.5; the first chorus is 41.2-70.1 s (D04 §4)
ECOU_SECTIONS = [{"start": 0.0, "end": 12.4, "label": "intro"}, {"start": 12.4, "end": 41.2, "label": "verse"},
                 {"start": 41.2, "end": 70.1, "label": "chorus"}]


def _round_half_up(x: float) -> int:
    return int(Decimal(repr(x)).quantize(Decimal(1), ROUND_HALF_UP))


def confidence(n_sources: int) -> str:
    return "high" if n_sources >= 5 else "medium" if n_sources >= 3 else "low" if n_sources >= 1 else "none"


def cluj_timeline() -> list[tuple[int, str | None, float | None, int]]:
    """(t, song ref, reaction, n_sources) for t = 0, 10, …, 4770 (D04 §3)."""
    rows: dict[int, tuple] = {}
    for ref, start, end, mean, peak, t_peak, n_users, _clips in CLUJ:
        windows = [t for t in range(0, CLUJ_END_T, 10) if start <= t < end]
        n = {t: max(1, _round_half_up(n_users * (0.6 if abs(t - t_peak) <= 20 else 0.35))) for t in windows}
        factor = {t: max(0.0, 1 - abs(t - t_peak) / 40) for t in windows}
        k = sum(n[t] * factor[t] for t in windows) / sum(n.values())
        b = (mean - peak * k) / (1 - k)
        for t in windows:
            rows[t] = (t, ref, round(b + (peak - b) * factor[t], 3), n[t])
    for t in range(0, CLUJ_END_T, 10):
        if t not in rows:
            applause = any(0 <= t - end < 30 for _r, _s, end, *_ in CLUJ)
            rows[t] = (t, None, 0.30, 1) if applause else (t, None, None, 0)
    return [rows[t] for t in sorted(rows)]


def seed_cluj_report(conn: psycopg.Connection, ids: dict) -> None:
    """The Cluj report inputs; needs `seed_radar`, `seed_setlists(cluj_reactions=False)` and `seed_zone_totals`."""
    cluj, songs = ids["concerts"]["ecou-cluj"], ids["songs"]
    conn.execute("UPDATE concerts SET demo_stats = %s WHERE id = %s", (Jsonb(DEMO_STATS), cluj))
    for position, (ref, start, end, mean, peak, t_peak, n_users, n_clips) in enumerate(CLUJ, start=1):
        conn.execute("INSERT INTO setlist_performed (concert_id, position, song_id, start_t, end_t, source)"
                     " VALUES (%s, %s, %s, %s, %s, 'seed')", (cluj, position, songs[ref], start, end))
        conn.execute("INSERT INTO reactions (concert_id, song_id, mean, peak, t_peak, n_clips, n_users, insufficient)"
                     " VALUES (%s, %s, %s, %s, %s, %s, %s, false)",
                     (cluj, songs[ref], mean, peak, t_peak, n_clips, n_users))
    with conn.cursor() as cur:
        cur.executemany("INSERT INTO reaction_timeline (concert_id, t, song_id, reaction, n_sources, confidence)"
                        " VALUES (%s, %s, %s, %s, %s, %s)",
                        [(cluj, t, songs[ref] if ref else None, reaction, n, confidence(n))
                         for t, ref, reaction, n in cluj_timeline()])
    for hhmm, severity, text in ISSUES:  # times are local, on the concert day
        conn.execute("INSERT INTO show_issues (concert_id, text, severity, created_at)"
                     " SELECT id, %s, %s, (date + %s::time) AT TIME ZONE timezone FROM concerts WHERE id = %s",
                     (text, severity, hhmm, cluj))


def cluj_world(conn: psycopg.Connection) -> dict:
    """Tour, venues, concerts, accounts, songs, tickets and the Cluj report inputs."""
    from tests.support.radar_data import seed_radar, seed_setlists, seed_zone_totals

    ids = seed_radar(conn)
    seed_setlists(conn, ids, cluj_reactions=False)
    seed_zone_totals(conn, ids)
    seed_cluj_report(conn, ids)
    return ids


def cluj_report() -> dict:
    """The Cluj report JSON of 20 §5 with all 14 songs (contracts example + D04 §1), for tests without a database."""
    import json
    from pathlib import Path

    from reports import aggregate as agg
    from tests.support.radar_data import SONGS

    root = Path(__file__).resolve().parents[2]
    report = json.loads((root / "contracts/json/examples/show_report.valid.json").read_text(encoding="utf-8"))
    titles = {ref: title for ref, title, _tempo in SONGS}
    report["songs"] = agg.song_rows([agg.Song(ref, pos, titles[ref], start, end, mean, peak, tp, clips, users, False)
                                     for pos, (ref, start, end, mean, peak, tp, users, clips) in enumerate(CLUJ, 1)])
    return report

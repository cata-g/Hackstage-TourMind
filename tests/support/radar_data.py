"""Tour Radar demo data from date-de-test/D01 (§1.3 concerts, §2.1/2.3 venues and zones, §3 tickets).

Until `make seed` (#14) loads testdata/, the radar tests insert this subset themselves. `ticket_sales_csv`
follows D01 §3.3: the cumulative per zone follows the shape of the curve and the daily sales add up exactly
to the zone totals of §3.2.
"""
from __future__ import annotations

from datetime import date, timedelta
from fractions import Fraction

import psycopg

SALES_CURVE = [(60, "0.15"), (45, "0.30"), (27, "0.45"), (20, "0.62"), (14, "0.70"), (6, "0.82"), (0, "1.00")]

VENUES = {  # ref: name, city, lat, lon, capacity, zones (code, name, type, capacity, x, y, w, h)
    "hala-somes": ("Hala Someș", "Cluj-Napoca", 46.77, 23.59, 1200,
                   [("A", "Standing față", "standing", 800, 0, 0, 600, 300),
                    ("B", "Tribună", "seated", 400, 0, 320, 600, 150)]),
    "sala-copou": ("Sala Copou", "Iași", 47.16, 27.59, 900,
                   [("A", "Parter", "standing", 600, 0, 0, 500, 300),
                    ("B", "Balcon", "seated", 300, 0, 320, 500, 120)]),
    "arena-tampa": ("Arena Tâmpa", "Brașov", 45.65, 25.61, 1000,
                    [("A", "Standing", "standing", 700, 100, 0, 500, 320),
                     ("B", "Tribuna stânga", "seated", 150, 0, 0, 90, 320),
                     ("C", "Tribuna dreapta", "seated", 150, 610, 0, 90, 320)]),
    "clubul-bega": ("Clubul Bega", "Timișoara", 45.75, 21.23, 800,
                    [("A", "Standing", "standing", 800, 0, 0, 500, 350)]),
}

CONCERTS = [  # code, venue, date, status, price, fees, cost
    ("ecou-cluj", "hala-somes", date(2027, 2, 27), "done", 120, "0.10", None),
    ("ecou-iasi", "sala-copou", date(2027, 3, 6), "planned", 120, "0.10", 62000),
    ("ecou-brasov", "arena-tampa", date(2027, 3, 20), "planned", 120, "0.10", 75000),
    ("ecou-timisoara", "clubul-bega", date(2027, 3, 27), "planned", 120, "0.10", None),
]

ZONE_TOTALS = {  # D01 §3.2, cumulative at 2027-02-28
    "ecou-cluj": {"A": 800, "B": 400},
    "ecou-iasi": {"A": 468, "B": 234},
    "ecou-brasov": {"A": 330, "B": 40, "C": 30},
    "ecou-timisoara": {"A": 392},
}

SALES_START = date(2026, 12, 15)
LAST_SALE = {"ecou-cluj": date(2027, 2, 26)}  # the others: 2027-02-28


def _share(days_before: int) -> Fraction:
    pts = [(d, Fraction(s)) for d, s in sorted(SALES_CURVE)]
    if days_before >= pts[-1][0]:
        return pts[-1][1]
    for (d0, s0), (d1, s1) in zip(pts, pts[1:]):
        if d0 <= days_before <= d1:
            return s0 + (s1 - s0) * Fraction(days_before - d0, d1 - d0)
    return pts[0][1]


def ticket_sales_csv() -> str:
    lines = ["concert_code,date,zone_code,sold"]
    for code, _venue, concert_date, *_ in CONCERTS:
        last = LAST_SALE.get(code, date(2027, 2, 28))
        days = [SALES_START + timedelta(n) for n in range((last - SALES_START).days + 1)]
        end_share = _share((concert_date - last).days)
        for zone, total in ZONE_TOTALS[code].items():
            previous = 0
            for day in days:
                cumulative = round(total * _share((concert_date - day).days) / end_share)
                if day == last:
                    cumulative = total
                sold = cumulative - previous
                previous = cumulative
                if sold:
                    lines.append(f"{code},{day.isoformat()},{zone},{sold}")
    return "\n".join(lines) + "\n"


def seed_radar(conn: psycopg.Connection) -> dict:
    """Inserts the tour, venues, zones, concerts, curve and the five demo accounts. Returns the ids."""
    ids: dict = {"concerts": {}, "users": {}}
    ids["tour"] = conn.execute(
        "INSERT INTO tours (name, artist_name, artist_tone) VALUES ('Ecou', 'Artist X', 'cald, direct, energic')"
        " RETURNING id").fetchone()[0]
    venue_ids = {}
    for ref, (name, city, lat, lon, capacity, zones) in VENUES.items():
        venue_ids[ref] = conn.execute(
            "INSERT INTO venues (name, city, lat, lon, capacity_total, rent_price_ron, data_label)"
            " VALUES (%s, %s, %s, %s, %s, 15000, 'demonstrativ') RETURNING id",
            (name, city, lat, lon, capacity)).fetchone()[0]
        for code, zname, ztype, zcap, x, y, w, h in zones:
            conn.execute(
                "INSERT INTO venue_zones (venue_id, code, name, type, capacity, geometry) VALUES (%s, %s, %s, %s, %s, %s)",
                (venue_ids[ref], code, zname, ztype, zcap,
                 psycopg.types.json.Jsonb({"kind": "rect", "x": x, "y": y, "w": w, "h": h})))
    for code, venue, concert_date, status, price, fees, cost in CONCERTS:
        ids["concerts"][code] = conn.execute(
            "INSERT INTO concerts (tour_id, venue_id, code, date, stage_time_local, status, ticket_price_ron, fees_pct,"
            " cost_total_ron, cost_source, data_label) VALUES (%s, %s, %s, %s, '21:00', %s, %s, %s, %s, %s, 'demonstrativ')"
            " RETURNING id",
            (ids["tour"], venue_ids[venue], code, concert_date, status, price, fees, cost,
             "manual" if cost else None)).fetchone()[0]
    for days_before, share in SALES_CURVE:
        conn.execute("INSERT INTO sales_curve (days_before, expected_share) VALUES (%s, %s)"
                     " ON CONFLICT (days_before) DO NOTHING", (days_before, share))
    for local, role in (("tm", "tour_manager"), ("artist", "artist"), ("crew", "crew"), ("label", "label"),
                        ("foto", "photographer")):
        user = conn.execute("INSERT INTO users (email, name, password_hash) VALUES (%s, %s, 'x') RETURNING id",
                            (f"{local}@{ids['tour'].hex[:8]}.test", local)).fetchone()[0]
        conn.execute("INSERT INTO tour_members (tour_id, user_id, role) VALUES (%s, %s, %s)", (ids["tour"], user, role))
        ids["users"][local] = user
    return ids


# D01 §1.2: ref, title, tempo (the 14 songs of the standard setlist; position 14 `acasa` is the encore)
SONGS = [
    ("inceput", "Început", "up"), ("drumul", "Drumul", "up"), ("neon", "Neon", "up"),
    ("ploaie", "Ploaie de vară", "slow"), ("fara-harta", "Fără hartă", "up"), ("scrisoare", "Scrisoare", "slow"),
    ("liniste", "Liniște", "slow"), ("foc", "Foc", "up"), ("ecou", "Ecou", "up"), ("oras", "Oraș de noapte", "up"),
    ("valuri", "Valuri", "up"), ("doi", "Doi", "up"), ("ultimul-tren", "Ultimul tren", "up"), ("acasa", "Acasă", "up"),
]
DURATIONS = {"inceput": 250, "drumul": 225, "neon": 210, "ploaie": 260, "fara-harta": 235, "scrisoare": 280,
             "liniste": 245, "foc": 200, "ecou": 270, "oras": 230, "valuri": 240, "doi": 215, "ultimul-tren": 255,
             "acasa": 300}

# D04 §1: ref → (mean, n_users, n_clips); no song is insufficient
CLUJ_REACTIONS = {
    "inceput": (0.52, 14, 18), "drumul": (0.61, 16, 21), "neon": (0.74, 22, 29), "ploaie": (0.38, 8, 10),
    "fara-harta": (0.57, 15, 19), "scrisoare": (0.33, 6, 7), "liniste": (0.29, 3, 4), "foc": (0.81, 27, 38),
    "ecou": (0.88, 33, 46), "oras": (0.66, 19, 25), "valuri": (0.59, 14, 18), "doi": (0.71, 21, 28),
    "ultimul-tren": (0.64, 17, 22), "acasa": (0.90, 30, 41),
}


def seed_setlists(conn: psycopg.Connection, ids: dict, *, cluj_reactions: bool = True) -> None:
    """Songs, the standard setlist for the 4 tour concerts and (optionally) the Cluj reactions of D04."""
    song_ids = {}
    for ref, title, tempo in SONGS:
        song_ids[ref] = conn.execute(
            "INSERT INTO songs (tour_id, ref, title, duration_s, tempo, is_title_track) VALUES (%s, %s, %s, %s, %s, %s)"
            " RETURNING id", (ids["tour"], ref, title, DURATIONS[ref], tempo, ref == "ecou")).fetchone()[0]
    for concert in ids["concerts"].values():
        for position, (ref, *_rest) in enumerate(SONGS, start=1):
            conn.execute("INSERT INTO setlist (concert_id, position, song_id, is_encore) VALUES (%s, %s, %s, %s)",
                         (concert, position, song_ids[ref], ref == "acasa"))
    if cluj_reactions:
        for ref, (mean, n_users, n_clips) in CLUJ_REACTIONS.items():
            conn.execute("INSERT INTO reactions (concert_id, song_id, mean, n_clips, n_users, insufficient)"
                         " VALUES (%s, %s, %s, %s, %s, false)",
                         (ids["concerts"]["ecou-cluj"], song_ids[ref], mean, n_clips, n_users))
    ids["songs"] = song_ids


def seed_live_concert_and_teaser(conn: psycopg.Connection, ids: dict, *, target: str = "ecou-brasov") -> None:
    """The live concert `ecou-demo` (D01 §1.3: filmed in December 2026, played before Cluj) and a ready teaser
    made from its clips that promotes `target` (11 §5.3). The city of the live venue is a stand-in."""
    venue = conn.execute(
        "INSERT INTO venues (name, city, capacity_total, data_label) VALUES ('sala concertului live', 'București', 500,"
        " 'real') RETURNING id").fetchone()[0]
    ids["concerts"]["ecou-demo"] = conn.execute(
        "INSERT INTO concerts (tour_id, venue_id, code, date, stage_time_local, status, uploads_open, data_label)"
        " VALUES (%s, %s, 'ecou-demo', '2026-12-12', '20:00', 'today', true, 'real') RETURNING id",
        (ids["tour"], venue)).fetchone()[0]
    ids["teaser"] = conn.execute(
        "INSERT INTO renders (concert_id, kind, target_concert_id, storage_key, width, height, duration_s, status)"
        " VALUES (%s, 'teaser', %s, %s, 1080, 1920, 15, 'ready') RETURNING id",
        (ids["concerts"]["ecou-demo"], ids["concerts"][target], "concerts/demo/renders/teaser.mp4")).fetchone()[0]


def seed_zone_totals(conn: psycopg.Connection, ids: dict, day: date = date(2027, 2, 20)) -> None:
    """The D01 §3.2 totals as one sales row per zone (the radar tests that need the daily CSV import it)."""
    for code, zones in ZONE_TOTALS.items():
        for zone, total in zones.items():
            conn.execute(
                "INSERT INTO ticket_sales (concert_id, date, zone_id, sold, source)"
                " SELECT c.id, %s, z.id, %s, 'seed' FROM concerts c JOIN venue_zones z ON z.venue_id = c.venue_id"
                " WHERE c.code = %s AND z.code = %s", (day, total, code, zone))

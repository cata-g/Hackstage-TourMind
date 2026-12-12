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

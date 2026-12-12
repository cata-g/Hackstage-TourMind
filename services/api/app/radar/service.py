"""Loads concerts, sales and reactions and assembles the /radar responses (23 §13).

Responses are built with every field, then `strip_costs` removes the cost keys for artist and label.
"""
from __future__ import annotations

from datetime import date
from typing import Any

import psycopg
from psycopg.rows import dict_row

from . import calc

_CONCERTS = """
SELECT c.id, c.code, c.date, c.stage_time_local, c.status, c.ticket_price_ron, c.fees_pct, c.cost_total_ron,
       c.cost_source, c.data_label, v.name AS venue_name, v.city, v.lat, v.lon, v.capacity_total
FROM concerts c JOIN venues v ON v.id = c.venue_id
WHERE {where}
ORDER BY c.date, c.stage_time_local, c.code"""


async def load_curve(conn: psycopg.AsyncConnection) -> list[tuple[int, Any]]:
    cur = await conn.execute("SELECT days_before, expected_share FROM sales_curve ORDER BY days_before")
    return [(d, s) for d, s in await cur.fetchall()]


async def _concerts(conn, where: str, params: tuple) -> list[dict]:
    cur = conn.cursor(row_factory=dict_row)
    await cur.execute(_CONCERTS.format(where=where), params)
    return await cur.fetchall()


async def _sold_until(conn, concert_ids: list, today: date) -> dict:
    """concert_id → (number of sales rows, tickets sold up to today)."""
    cur = await conn.execute(
        """SELECT concert_id, count(*), coalesce(sum(sold) FILTER (WHERE date <= %s), 0)
           FROM ticket_sales WHERE concert_id = ANY(%s) GROUP BY concert_id""", (today, concert_ids))
    return {cid: (n, int(sold)) for cid, n, sold in await cur.fetchall()}


async def _reactions(conn, concert_ids: list) -> dict:
    """concert_id → evening mean (plain mean of the song means, without `insufficient`) and the top song."""
    cur = await conn.execute(
        """SELECT r.concert_id, r.mean, s.ref, s.title
           FROM reactions r JOIN songs s ON s.id = r.song_id
           WHERE r.concert_id = ANY(%s) AND NOT r.insufficient AND r.mean IS NOT NULL""", (concert_ids,))
    by_concert: dict = {}
    for cid, mean, ref, title in await cur.fetchall():
        by_concert.setdefault(cid, []).append((float(mean), ref, title))
    out = {}
    for cid, rows in by_concert.items():
        top = max(rows, key=lambda r: r[0])
        out[cid] = {"mean": round(sum(r[0] for r in rows) / len(rows), 4),
                    "moment": {"song_ref": top[1], "title": top[2], "mean": round(top[0], 4)},
                    "n_songs": len(rows)}
    return out


def _is_played(row: dict, today: date) -> bool:
    return row["status"] == "done" or row["date"] < today


def _num(value) -> float | None:
    return None if value is None else float(value)


def concert_item(row: dict, today: date, curve, sales: tuple[int, int] | None, reaction: dict | None) -> dict:
    played = _is_played(row, today)
    item: dict[str, Any] = {
        "id": str(row["id"]),
        "code": row["code"],
        "date": row["date"].isoformat(),
        "stage_time_local": row["stage_time_local"].strftime("%H:%M"),
        "city": row["city"],
        "venue_name": row["venue_name"],
        "lat": row["lat"],
        "lon": row["lon"],
        "capacity": row["capacity_total"],
        "data_label": row["data_label"],
        "played": played,
        "reaction": reaction if played else None,
        "ticket_price_ron": _num(row["ticket_price_ron"]),
        "fees_pct": _num(row["fees_pct"]),
        "cost_total_ron": _num(row["cost_total_ron"]),
        "cost_source": row["cost_source"],
    }
    pace = None
    if played:
        status, label = "played", "jucat"
    elif not sales or sales[0] == 0:
        status, label = "no_data", "fără date de vânzare"
    else:
        days_before = (row["date"] - today).days
        pace = calc.compute_pace(sales[1], row["capacity_total"], days_before, curve)
        status, label = (pace.status, "sold out" if pace.sold_out else None) if pace else ("no_data", "fără curbă de vânzare")
    item["radar_status"] = status
    item["radar_label"] = label
    item["pace"] = pace.as_dict() if pace else None
    if not played:
        item.update(calc.break_even_block(cost_total_ron=row["cost_total_ron"], ticket_price_ron=row["ticket_price_ron"],
                                          fees_pct=row["fees_pct"], pace=pace))
    return item


async def tour_radar(conn, tour_id, today: date) -> dict:
    rows = await _concerts(conn, "c.tour_id = %s", (tour_id,))
    ids = [r["id"] for r in rows]
    curve = await load_curve(conn)
    sales = await _sold_until(conn, ids, today)
    reactions = await _reactions(conn, ids)
    return {
        "tour_id": str(tour_id),
        "today": today.isoformat(),
        "curve_label": calc.CURVE_LABEL,
        "concerts": [concert_item(r, today, curve, sales.get(r["id"]), reactions.get(r["id"])) for r in rows],
    }


async def _planned_setlist(conn, concert_id) -> list[dict]:
    """Planned setlist with each song's score: mean of `reactions.mean` over the tour's played concerts before
    this one, weighted with `n_users`, without `insufficient` (23 §8); None = "fără date"."""
    cur = conn.cursor(row_factory=dict_row)
    await cur.execute(
        """SELECT sl.position, s.ref, s.title, s.tempo, sl.is_encore,
                  sum(r.mean * r.n_users) / nullif(sum(r.n_users), 0) AS score, count(r.concert_id) AS n_concerts
           FROM setlist sl JOIN songs s ON s.id = sl.song_id JOIN concerts c ON c.id = sl.concert_id
           LEFT JOIN (reactions r JOIN concerts pc ON pc.id = r.concert_id)
                  ON r.song_id = s.id AND NOT r.insufficient AND r.mean IS NOT NULL AND r.n_users > 0
                 AND pc.status = 'done' AND pc.date < c.date AND pc.tour_id = c.tour_id
           WHERE sl.concert_id = %s
           GROUP BY sl.position, s.ref, s.title, s.tempo, sl.is_encore ORDER BY sl.position""", (concert_id,))
    return [{**r, "score": None if r["score"] is None else round(float(r["score"]), 4)} for r in await cur.fetchall()]


async def concert_radar(conn, concert_id, today: date, presign=None) -> dict | None:
    rows = await _concerts(conn, "c.id = %s", (concert_id,))
    if not rows:
        return None
    row = rows[0]
    curve = await load_curve(conn)
    sales = await _sold_until(conn, [row["id"]], today)
    reactions = await _reactions(conn, [row["id"]])
    item = concert_item(row, today, curve, sales.get(row["id"]), reactions.get(row["id"]))

    cur = await conn.execute(
        """SELECT date, sum(sold) FROM ticket_sales WHERE concert_id = %s AND date <= %s
           GROUP BY date ORDER BY date""", (concert_id, today))
    cumulative = 0
    by_day = []
    for day, sold in await cur.fetchall():
        cumulative += int(sold)
        expected = calc.expected_share(curve, (row["date"] - day).days)
        by_day.append({"date": day.isoformat(), "sold": int(sold), "cumulative": cumulative,
                       "expected_cumulative": None if expected is None else round(float(expected) * row["capacity_total"], 1)})

    cur = await conn.execute(
        """SELECT z.code, z.name, z.type, z.capacity, z.geometry,
                  coalesce(sum(t.sold) FILTER (WHERE t.date <= %s), 0)
           FROM concerts c JOIN venue_zones z ON z.venue_id = c.venue_id
           LEFT JOIN ticket_sales t ON t.zone_id = z.id AND t.concert_id = c.id
           WHERE c.id = %s GROUP BY z.id ORDER BY z.code""", (today, concert_id))
    zones = [{"code": code, "name": name, "type": ztype, "type_label": "cu locuri" if ztype == "seated" else "în picioare",
              "capacity": cap, "geometry": geom, "sold": int(sold),
              "sold_pct": round(int(sold) / cap, 4) if cap else None}
             for code, name, ztype, cap, geom, sold in await cur.fetchall()]
    cur = await conn.execute(
        "SELECT coalesce(sum(sold), 0) FROM ticket_sales WHERE concert_id = %s AND zone_id IS NULL AND date <= %s",
        (concert_id, today))
    unzoned = int((await cur.fetchone())[0])

    cur = conn.cursor(row_factory=dict_row)
    await cur.execute(
        """SELECT DISTINCT ON (kind) id, kind, ref_id, payload, status, edited_payload, comment, proposed_by,
                  decided_at, created_at
           FROM approvals WHERE concert_id = %s AND kind IN ('post', 'setlist')
           ORDER BY kind, created_at DESC""", (concert_id,))
    proposals = [{**p, "id": str(p["id"]), "ref_id": str(p["ref_id"]) if p["ref_id"] else None,
                  "decided_at": p["decided_at"].isoformat() if p["decided_at"] else None,
                  "created_at": p["created_at"].isoformat(), "teaser": None} for p in await cur.fetchall()]
    for p in proposals:
        if p["kind"] == "post" and p["ref_id"]:
            c2 = await conn.execute("SELECT status, storage_key FROM renders WHERE id = %s", (p["ref_id"],))
            render = await c2.fetchone()
            if render:
                p["teaser"] = {"id": p["ref_id"], "status": render[0],
                               "url": presign(render[1]) if presign and render[1] else None}

    return {
        "today": today.isoformat(),
        "concert": item,
        "sales_by_day": by_day,
        "zones": zones,
        "unzoned_sold": unzoned,
        "sales_curve": [{"days_before": d, "expected_share": float(s)} for d, s in curve],
        "curve_label": calc.CURVE_LABEL,
        "proposals": proposals,
        "setlist": await _planned_setlist(conn, concert_id),
    }

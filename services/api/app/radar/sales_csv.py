"""Ticket sales CSV (02 §5.3): `concert_code,date,zone_code,sold`, daily (not cumulative) sales.

Rows are upserted on (concert, date, zone) so importing the same file twice writes each row once (TR-01).
The file is checked as a whole first: one bad row and nothing is written.
"""
from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from datetime import date

import psycopg

COLUMNS = ("concert_code", "date", "zone_code", "sold")


@dataclass(frozen=True)
class SaleRow:
    line: int
    concert_code: str
    date: date
    zone_code: str | None  # None = sale without a zone
    sold: int


class CsvError(ValueError):
    def __init__(self, errors: list[dict]):
        super().__init__(f"{len(errors)} invalid rows")
        self.errors = errors


def parse(text: str) -> list[SaleRow]:
    """Syntax only (columns, dates, integers); codes are checked against the database in `upsert`."""
    reader = csv.DictReader(io.StringIO(text.lstrip("﻿")))
    header = tuple(h.strip() for h in (reader.fieldnames or ()))
    if header != COLUMNS:
        raise CsvError([{"line": 1, "msg": f"antetul trebuie să fie {','.join(COLUMNS)}"}])
    rows: list[SaleRow] = []
    errors: list[dict] = []
    for line, raw in enumerate(reader, start=2):
        values = {k.strip(): (v or "").strip() for k, v in raw.items() if k is not None}
        if not any(values.values()):
            continue
        if None in raw:
            errors.append({"line": line, "msg": "prea multe coloane"})
            continue
        try:
            day = date.fromisoformat(values["date"])
        except ValueError:
            errors.append({"line": line, "msg": f"dată invalidă: {values['date']!r} (AAAA-LL-ZZ)"})
            continue
        try:
            sold = int(values["sold"])
        except ValueError:
            errors.append({"line": line, "msg": f"„sold” trebuie să fie un număr întreg: {values['sold']!r}"})
            continue
        if sold < 0:
            errors.append({"line": line, "msg": "„sold” nu poate fi negativ"})
            continue
        if not values["concert_code"]:
            errors.append({"line": line, "msg": "lipsește concert_code"})
            continue
        rows.append(SaleRow(line, values["concert_code"], day, values["zone_code"] or None, sold))
    seen: dict[tuple, int] = {}
    for row in rows:
        key = (row.concert_code, row.date, row.zone_code)
        if key in seen:
            errors.append({"line": row.line, "msg": f"rând duplicat (la fel ca linia {seen[key]})"})
        seen.setdefault(key, row.line)
    if errors:
        raise CsvError(sorted(errors, key=lambda e: e["line"]))
    return rows


_UPSERT = """
INSERT INTO ticket_sales (concert_id, date, zone_id, sold, source)
VALUES (%s, %s, %s, %s, 'csv')
ON CONFLICT (concert_id, date, zone_id) DO UPDATE SET sold = EXCLUDED.sold, source = 'csv'
RETURNING (xmax = 0) AS inserted"""


async def upsert(conn: psycopg.AsyncConnection, tour_id: str, rows: list[SaleRow]) -> dict:
    """Resolves codes within the tour and upserts. Call inside a transaction. Raises CsvError."""
    cur = await conn.execute(
        """SELECT c.code, c.id, z.code, z.id
           FROM concerts c LEFT JOIN venue_zones z ON z.venue_id = c.venue_id
           WHERE c.tour_id = %s""", (tour_id,))
    concerts: dict[str, object] = {}
    zones: dict[tuple[str, str], object] = {}
    for concert_code, concert_id, zone_code, zone_id in await cur.fetchall():
        concerts[concert_code] = concert_id
        if zone_code is not None:
            zones[(concert_code, zone_code)] = zone_id

    errors = []
    resolved = []
    for row in rows:
        if row.concert_code not in concerts:
            errors.append({"line": row.line, "msg": f"concertul {row.concert_code!r} nu e în acest turneu"})
            continue
        zone_id = None
        if row.zone_code is not None:
            zone_id = zones.get((row.concert_code, row.zone_code))
            if zone_id is None:
                errors.append({"line": row.line,
                               "msg": f"zona {row.zone_code!r} nu există în sala concertului {row.concert_code}"})
                continue
        resolved.append((concerts[row.concert_code], row.date, zone_id, row.sold))
    if errors:
        raise CsvError(errors)

    inserted = 0
    for params in resolved:
        cur = await conn.execute(_UPSERT, params)
        inserted += bool((await cur.fetchone())[0])
    return {"rows": len(resolved), "inserted": inserted, "updated": len(resolved) - inserted,
            "concerts": sorted({r.concert_code for r in rows})}

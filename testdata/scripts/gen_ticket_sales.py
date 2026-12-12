#!/usr/bin/env python3
"""Generates testdata/tickets/ticket_sales.csv and ticket_sales_2027-03-07.csv (date-de-test/D01 §3.2-3.3).

Deterministic, standard library only. Run from the repo root: `python3 testdata/scripts/gen_ticket_sales.py`.

- Sales start on 2026-12-15. The last sales day is 2027-02-28, and 2027-02-26 for Cluj (sold out, already played).
- For each concert and zone, the cumulative on day d follows the shape of the expected curve:
  total × S(d) / S(last day), with S(d) the expected share at days_before(d) (linear interpolation; 0.15 past 60 days).
- The daily sale is the difference between consecutive rounded cumulatives, and the last day is set to the total,
  so every zone adds up exactly to D01 §3.2.
- The P1 file holds Brașov only, 2027-03-01 … 2027-03-07: the D01 §3.2 differences (A +110, B +25, C +15) split
  evenly over the 7 days; the remainder goes one ticket at a time to the first days.
Concert dates come from testdata/tour.json, the curve from testdata/tickets/sales_curve.json.
"""
from __future__ import annotations

import json
from datetime import date, timedelta
from fractions import Fraction
from pathlib import Path

TESTDATA = Path(__file__).resolve().parent.parent
SALES_START = date(2026, 12, 15)
LAST_SALE = date(2027, 2, 28)
LAST_SALE_BY_CONCERT = {"ecou-cluj": date(2027, 2, 26)}

# D01 §3.2: cumulative per zone at 2027-02-28
ZONE_TOTALS = {
    "ecou-cluj": {"A": 800, "B": 400},
    "ecou-iasi": {"A": 468, "B": 234},
    "ecou-brasov": {"A": 330, "B": 40, "C": 30},
    "ecou-timisoara": {"A": 392},
}
# D01 §3.2 (P1): Brașov, sold between 2027-03-01 and 2027-03-07
BRASOV_MARCH = {"A": 110, "B": 25, "C": 15}
MARCH_DAYS = [date(2027, 3, 1) + timedelta(n) for n in range(7)]

HEADER = "concert_code,date,zone_code,sold"


def share_at(curve: list[tuple[int, Fraction]], days_before: int) -> Fraction:
    pts = sorted(curve)
    if days_before >= pts[-1][0]:
        return pts[-1][1]
    for (d0, s0), (d1, s1) in zip(pts, pts[1:]):
        if d0 <= days_before <= d1:
            return s0 + (s1 - s0) * Fraction(days_before - d0, d1 - d0)
    return pts[0][1]


def daily_sales(curve, concert_date: date, last: date, total: int) -> list[tuple[date, int]]:
    end_share = share_at(curve, (concert_date - last).days)
    out, previous = [], 0
    day = SALES_START
    while day <= last:
        cumulative = total if day == last else round(total * share_at(curve, (concert_date - day).days) / end_share)
        if cumulative - previous:
            out.append((day, cumulative - previous))
        previous = cumulative
        day += timedelta(1)
    return out


def even_split(total: int, n: int) -> list[int]:
    base, extra = divmod(total, n)
    return [base + (1 if i < extra else 0) for i in range(n)]


def main() -> None:
    tour = json.loads((TESTDATA / "tour.json").read_text(encoding="utf-8"))
    dates = {c["code"]: date.fromisoformat(c["date"]) for c in tour["concerts"]}
    curve = [(p["days_before"], Fraction(str(p["expected_share"])))
             for p in json.loads((TESTDATA / "tickets" / "sales_curve.json").read_text(encoding="utf-8"))]
    lines = [HEADER]
    for code, zones in ZONE_TOTALS.items():
        last = LAST_SALE_BY_CONCERT.get(code, LAST_SALE)
        for zone, total in zones.items():
            lines += [f"{code},{day.isoformat()},{zone},{sold}" for day, sold in daily_sales(curve, dates[code], last, total)]
    (TESTDATA / "tickets" / "ticket_sales.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")

    march = [HEADER]
    for day_index, day in enumerate(MARCH_DAYS):
        for zone, total in BRASOV_MARCH.items():
            march.append(f"ecou-brasov,{day.isoformat()},{zone},{even_split(total, len(MARCH_DAYS))[day_index]}")
    (TESTDATA / "tickets" / "ticket_sales_2027-03-07.csv").write_text("\n".join(march) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

"""Sales pace, projection and break-even (23 §5, §6). Pure functions, exact arithmetic.

Money and shares come from Postgres as Decimal; computing with Fraction keeps the thresholds exact
(a ratio of exactly 0.95 is green, `ceil(75000 / 108)` is 695, not 694.99… rounded the wrong way).
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from fractions import Fraction
from typing import Any, Iterable, Sequence

Number = int | float | Decimal | Fraction

GREEN_MIN = Fraction(95, 100)
YELLOW_MIN = Fraction(85, 100)
YELLOW_ALERT_FACTOR = Fraction(115, 100)

DISCLAIMER = "Estimare, nu consultanță financiară."
MISSING_COST_MESSAGE = "Adaugă costul total al concertului ca să vezi pragul"
CURVE_LABEL = "curbă de vânzare estimată"

# keys the API never sends to artist and label (01 §4, TR-09); stripped recursively
COST_KEYS = frozenset({
    "cost_total_ron", "cost_source", "fees_pct", "net_price", "break_even", "break_even_alert",
    "cost_missing_message", "rent_price_ron",
})


def _frac(value: Number) -> Fraction:
    # Fraction(float) would keep the binary error of 0.95; go through the decimal string instead
    return Fraction(str(value)) if isinstance(value, float) else Fraction(value)


def expected_share(curve: Sequence[tuple[int, Number]], days_before: int) -> Fraction | None:
    """Expected cumulative share at `days_before`, linear between points, nearest end outside the curve."""
    points = sorted((int(d), _frac(s)) for d, s in curve)
    if not points:
        return None
    if days_before <= points[0][0]:
        return points[0][1]
    if days_before >= points[-1][0]:
        return points[-1][1]
    for (d0, s0), (d1, s1) in zip(points, points[1:]):
        if d0 <= days_before <= d1:
            return s0 + (s1 - s0) * Fraction(days_before - d0, d1 - d0)
    raise AssertionError("unreachable")


def pace_status(ratio: Number) -> str:
    """green ≥ 0.95 · yellow 0.85–0.95 · red < 0.85 (23 §5)."""
    r = _frac(ratio)
    if r >= GREEN_MIN:
        return "green"
    if r >= YELLOW_MIN:
        return "yellow"
    return "red"


@dataclass(frozen=True)
class Pace:
    sold_to_date: int
    capacity: int
    days_before: int
    sold_pct: Fraction
    expected_pct: Fraction
    ratio: Fraction
    status: str  # green | yellow | red
    sold_out: bool
    projected: int

    def as_dict(self) -> dict[str, Any]:
        return {
            "sold_to_date": self.sold_to_date,
            "capacity": self.capacity,
            "days_before": self.days_before,
            "sold_pct": round(float(self.sold_pct), 4),
            "expected_pct": round(float(self.expected_pct), 4),
            "ratio": round(float(self.ratio), 3),
            "status": self.status,
            "sold_out": self.sold_out,
            "label": "sold out" if self.sold_out else None,
            "projected": self.projected,
            "curve_label": CURVE_LABEL,
        }


def compute_pace(sold_to_date: int, capacity: int, days_before: int,
                 curve: Sequence[tuple[int, Number]]) -> Pace | None:
    """None when there is no curve to compare with."""
    expected = expected_share(curve, days_before)
    if expected is None or expected <= 0 or capacity <= 0:
        return None
    sold_pct = Fraction(sold_to_date, capacity)
    ratio = sold_pct / expected
    sold_out = sold_to_date >= capacity
    projected = min(capacity, math.floor(Fraction(sold_to_date) / expected))
    return Pace(sold_to_date=sold_to_date, capacity=capacity, days_before=days_before, sold_pct=sold_pct,
                expected_pct=expected, ratio=ratio, status="green" if sold_out else pace_status(ratio),
                sold_out=sold_out, projected=projected)


def net_price(ticket_price_ron: Number, fees_pct: Number) -> Fraction:
    return _frac(ticket_price_ron) * (1 - _frac(fees_pct))


def break_even_tickets(cost_total_ron: Number, ticket_price_ron: Number, fees_pct: Number) -> int | None:
    """`ceil(cost / net_price)`; None when the net price is not positive."""
    net = net_price(ticket_price_ron, fees_pct)
    if net <= 0:
        return None
    return math.ceil(_frac(cost_total_ron) / net)


def alert_level(projected: int, break_even: int) -> str | None:
    """red below the threshold, yellow below 1.15 × threshold (23 §6)."""
    if projected < break_even:
        return "red"
    if projected < YELLOW_ALERT_FACTOR * break_even:
        return "yellow"
    return None


def ro_count(n: int, singular: str, plural: str) -> str:
    """Romanian numerals: "1 bilet", "6 bilete", "20 de bilete", "105 bilete", "120 de bilete"."""
    if n == 1:
        return f"1 {singular}"
    rest = abs(n) % 100
    return f"{n} de {plural}" if rest == 0 and n != 0 or rest >= 20 else f"{n} {plural}"


def _days_left(days_before: int) -> str:
    if days_before <= 0:
        return "Concertul e azi."
    if days_before == 1:
        return "Mai este o zi."
    return f"Mai sunt {ro_count(days_before, 'zi', 'zile')}."


def alert_text(level: str, projected: int, break_even: int, days_before: int) -> str:
    sold = ro_count(projected, "bilet", "bilete")
    if level == "red":
        body = (f"La ritmul actual vinzi aproximativ {sold}. "
                f"Ca să nu pierzi bani îți trebuie {break_even}. {_days_left(days_before)}")
    else:
        body = (f"La ritmul actual vinzi aproximativ {sold}, aproape de pragul de "
                f"{ro_count(break_even, 'bilet', 'bilete')}. {_days_left(days_before)}")
    return f"{body} {DISCLAIMER}"


def break_even_block(*, cost_total_ron: Number | None, ticket_price_ron: Number | None, fees_pct: Number | None,
                     pace: Pace | None) -> dict[str, Any]:
    """The tour-manager-only fields of a concert: net price, threshold, alert or the missing-cost hint."""
    fees = Decimal("0.10") if fees_pct is None else fees_pct
    out: dict[str, Any] = {"net_price": None, "break_even": None, "break_even_alert": None,
                           "cost_missing_message": None}
    if ticket_price_ron is not None:
        out["net_price"] = round(float(net_price(ticket_price_ron, fees)), 2)
    if cost_total_ron is None:
        out["cost_missing_message"] = MISSING_COST_MESSAGE
        return out
    if ticket_price_ron is None:
        return out
    threshold = break_even_tickets(cost_total_ron, ticket_price_ron, fees)
    out["break_even"] = threshold
    # a sold-out concert gets no alert (23 §16)
    if threshold is not None and pace is not None and not pace.sold_out:
        level = alert_level(pace.projected, threshold)
        if level:
            out["break_even_alert"] = {
                "level": level,
                "text": alert_text(level, pace.projected, threshold, pace.days_before),
                "disclaimer": DISCLAIMER,
            }
    return out


def strip_costs(value: Any) -> Any:
    """Copy of `value` without any cost key, at any depth (TR-09)."""
    if isinstance(value, dict):
        return {k: strip_costs(v) for k, v in value.items() if k not in COST_KEYS}
    if isinstance(value, list):
        return [strip_costs(v) for v in value]
    return value


def sold_until(sales: Iterable[tuple[date, int]], today: date) -> int:
    return sum(sold for day, sold in sales if day <= today)

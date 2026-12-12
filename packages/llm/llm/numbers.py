"""`check_numbers` (00 §6.5, 20 §6): every number in a generated text must exist in the source data.

Romanian formats: `0,62` (decimal comma), `1.200` (thousands dot), `1.200,5`, `15,5%`. A dot followed by anything
other than groups of three digits is read as a decimal point (`0.62`). A number matches a value from the data when
the value, rounded to the decimals written, equals it (`0,6164` → `0,62`); a percentage also matches value × 100
(`0,62` → `62%`). Numbers inside strings of the data count too (`"2027-03-20"` gives 2027, 3 and 20).
"""
from __future__ import annotations

import re
from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any, Iterable

_NUMBER = re.compile(r"(?<![\w.,])(\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:[.,]\d+)?)(?![\w])(\s*%)?")
_PLAIN = re.compile(r"\d+(?:[.,]\d+)?")


def _parse(raw: str) -> tuple[Decimal, int]:
    """(value, decimals written) for one number as matched by _NUMBER."""
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+(?:,\d+)?", raw):  # 1.200 / 1.200,5
        whole, _, frac = raw.replace(".", "").partition(",")
    else:
        whole, _, frac = raw.replace(",", ".").partition(".")
    return Decimal(f"{whole}.{frac}" if frac else whole), len(frac)


def numbers_in(text: str) -> list[tuple[str, Decimal, int, bool]]:
    """(as written, value, decimals, is a percentage) for every number in `text`."""
    out = []
    for m in _NUMBER.finditer(text):
        value, decimals = _parse(m.group(1))
        out.append((m.group(0).strip(), value, decimals, bool(m.group(2))))
    return out


def _values(data: Any) -> Iterable[Decimal]:
    if isinstance(data, bool) or data is None:
        return
    if isinstance(data, (int, float)):
        try:
            yield Decimal(str(data))
        except InvalidOperation:
            pass
    elif isinstance(data, str):
        for raw in _PLAIN.findall(data):
            yield Decimal(raw.replace(",", "."))
    elif isinstance(data, dict):
        for v in data.values():
            yield from _values(v)
    elif isinstance(data, (list, tuple, set, frozenset, range)):
        for v in data:
            yield from _values(v)


def _matches(value: Decimal, decimals: int, percent: bool, source: Decimal, tolerance: Decimal) -> bool:
    quantum = Decimal(1).scaleb(-decimals)
    for candidate in ((source, source * 100) if percent else (source,)):
        for rounding in (ROUND_HALF_UP, ROUND_HALF_EVEN):
            if abs(candidate.quantize(quantum, rounding=rounding) - value) <= tolerance:
                return True
    return False


def check_numbers(text: str, data: Any, tolerance: float = 0) -> list[str]:
    """The numbers in `text` (as written) that do not exist in `data`; [] when every number is backed by the data.

    `tolerance` is absolute, in the units written (e.g. 1 lets "645 de bilete" match 644.4 and 645.6 alike).
    """
    sources = set(_values(data))
    tol = Decimal(str(tolerance))
    bad: list[str] = []
    for written, value, decimals, percent in numbers_in(text):
        if not any(_matches(value, decimals, percent, s, tol) for s in sources) and written not in bad:
            bad.append(written)
    return bad

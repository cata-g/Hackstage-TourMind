"""Rider Auditor test data (date-de-test/D02): the rider PDFs, the expected requirements and their matching rule."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "testdata" / "docs"
EXPECTED = ROOT / "testdata" / "expected"
RIDER_PDF = DOCS / "rider_artistx_2027.pdf"
SCANNED_PDF = DOCS / "rider_scanat.pdf"
TOUR_VENUES = ("hala-somes", "sala-copou", "arena-tampa", "clubul-bega")


def expected_items() -> dict:
    return json.loads((EXPECTED / "rider_items.json").read_text(encoding="utf-8"))


def expected_venue(ref: str) -> dict:
    return json.loads((EXPECTED / f"rider_{ref}.json").read_text(encoding="utf-8"))


def _key(item: dict) -> tuple:
    return (item["category"], item["item_normalized"], item["qty"], item["channel"])


def mismatches(items: list[dict]) -> list[str]:
    """D02 §2: R01-R13 match exactly on category, item_normalized, qty and channel; backline: 11 items, all
    brought by the band. Returns what differs ([] = the 24 expected requirements)."""
    exp = expected_items()["items"]
    want = sorted(_key(i) for i in exp if i["category"] != "backline")
    got = sorted(_key(i) for i in items if i["category"] != "backline")
    out = [f"missing {k}" for k in want if k not in got] + [f"unexpected {k}" for k in got if k not in want]
    backline = [i for i in items if i["category"] == "backline"]
    if len(backline) != 11 or not all(i["brought_by_band"] for i in backline):
        out.append(f"backline: {len(backline)} items, brought by band: {[i['brought_by_band'] for i in backline]}")
    if len(items) != expected_items()["count"]:
        out.append(f"{len(items)} requirements instead of {expected_items()['count']}")
    return out

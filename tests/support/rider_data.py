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


VENUES_DIR = ROOT / "testdata" / "venues"


def venue_sheet(ref: str) -> dict:
    return json.loads((VENUES_DIR / f"{ref}.json").read_text(encoding="utf-8"))


def seed_venue_sheets(conn, venue_ids: dict) -> None:
    """Fills the radar venues (`seed_radar`) with their technical sheet from testdata/venues/ (D01 §2), as the
    seed (#14) will: stage, power, contact, language and `venue_equipment`."""
    from rider.normalize import normalize
    from psycopg.types.json import Jsonb

    for ref, venue_id in venue_ids.items():
        v = venue_sheet(ref)
        stage = v["stage"] or {}
        contact = v["contact"] or {}
        conn.execute(
            "UPDATE venues SET stage_width_m = %s, stage_depth_m = %s, power_32a_circuits = %s, language = %s,"
            " production_contact_name = %s, production_contact_email = %s, production_contact_phone = %s"
            " WHERE id = %s",
            (stage.get("width_m"), stage.get("depth_m"), v["power_32a_circuits"], v["language"], contact.get("name"),
             contact.get("email"), contact.get("phone"), venue_id))
        conn.execute("DELETE FROM venue_equipment WHERE venue_id = %s", (venue_id,))
        for e in v["equipment"]:
            conn.execute("INSERT INTO venue_equipment (venue_id, category, item, item_normalized, qty, spec)"
                         " VALUES (%s, %s, %s, %s, %s, %s)",
                         (venue_id, e["category"], e["item"], normalize(e["item"]), e["qty"],
                          Jsonb(e["spec"]) if e.get("spec") else None))


def seed_rider(conn, tour_id) -> str:
    """A rider already extracted: the 24 requirements of expected/rider_items.json (#36 can start from them)."""
    from rider.normalize import normalize
    from psycopg.types.json import Jsonb

    doc = conn.execute("INSERT INTO documents (tour_id, kind, title, storage_key, mime, visibility) VALUES"
                       " (%s, 'rider', 'rider_artistx_2027.pdf', NULL, 'application/pdf', 'team') RETURNING id",
                       (tour_id,)).fetchone()[0]
    version = conn.execute("SELECT coalesce(max(version), 0) + 1 FROM riders WHERE tour_id = %s", (tour_id,)).fetchone()[0]
    rider = conn.execute(
        "INSERT INTO riders (tour_id, document_id, version, status, extraction) VALUES (%s, %s, %s, 'done', %s)"
        " RETURNING id", (tour_id, doc, version, Jsonb({"message": expected_items()["extraction_message"], "ok": True,
                                                        "source": "rules"}))).fetchone()[0]
    for it in expected_items()["items"]:
        name = it.get("item") or it["item_normalized"]
        conn.execute(
            "INSERT INTO rider_items (rider_id, category, item, item_normalized, qty, channel, spec, brought_by_band,"
            " notes, source_page, raw_text) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (rider, it["category"], name, it.get("item_normalized") or normalize(name), it["qty"], it["channel"],
             Jsonb(it["spec"]) if it["spec"] else None, it["brought_by_band"], it["notes"], it["source_page"],
             RAW_TEXT.get(it["id"])))
    return str(rider)


# the input list rows of D02 §1 behind each requirement (what `rider_extract` keeps in raw_text)
RAW_TEXT = {
    "R01": "1 | Kick | Shure Beta 91A",
    "R02": "2 | Snare | Shure SM57 / 4–5 | Tom 1, Tom 2 | 2 × Shure SM57 / 11 | Guitar | Shure SM57",
    "R03": "3 | Hi-hat | Shure SM81 | band supplies / 6–7 | Overhead L/R | 2 × Shure SM81 | band supplies",
    "R04": "8 | Bass | Active DI / 9–10 | Keys L/R | 2 × Active DI / 15–16 | Playback L/R | 2 × Active DI"
           " / Please provide 1 spare active DI.",
    "R05": "12 | Lead vocal | Shure KSM9 | short boom",
    "R06": "13–14 | Backing vocals | 2 × Shure SM58",
    "R13": "Power: 3x 32A CEE on stage left.",
}

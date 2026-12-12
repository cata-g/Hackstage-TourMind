"""The rule-based comparison of the rider with a venue sheet (21 §5.2, #36). Code, not an LLM.

The rules, in order; the first one that applies decides:

| situation                                                        | result                                        |
|------------------------------------------------------------------|-----------------------------------------------|
| brought by the band                                               | green, „adus de trupă”                        |
| the venue has no technical sheet at all                           | yellow, „fișa sălii lipsește”                 |
| the venue has the same equipment, enough of it                    | green                                         |
| the venue has an equivalent (equipment_equivalents.json)          | yellow, „echivalent, de confirmat”            |
| a proposed match for an unknown name (LLM, P1)                    | at most yellow                                |
| pieces missing in the `di` category (easy for the band to bring)  | yellow, „lipsesc {n}, se pot aduce de trupă”  |
| the sheet says nothing about the category                         | yellow, „fișa sălii nu menționează, de confirmat” |
| missing or too few (monitors, power, microphones…)                | red                                           |
| stage or riser smaller than the minimum of the rider              | red                                           |

`hospitality`, `other` (and `foh`, `lighting` until RID-13) get no check and stay out of the totals (21 §4).
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Callable

from rider.normalize import equivalents, normalize

NOT_CHECKED = frozenset({"hospitality", "other", "foh", "lighting"})
SEVERITY = {"green": 0, "yellow": 1, "red": 2}
BAND = "adus de trupă"
NO_SHEET = "fișa sălii lipsește, de confirmat"
NOT_MENTIONED = "fișa sălii nu menționează, de confirmat"


@dataclass
class Venue:
    name: str
    stage: tuple[float, float] | None  # width, depth (m)
    power_32a: int | None
    equipment: list[dict] = field(default_factory=list)  # category, item, item_normalized, qty, spec

    @property
    def has_sheet(self) -> bool:
        return bool(self.equipment) or self.stage is not None or self.power_32a is not None

    @property
    def categories(self) -> set[str]:
        return {e["category"] for e in self.equipment}

    def find(self, category: str, key: str) -> list[dict]:
        same = [e for e in self.equipment if e["category"] == category and e["item_normalized"] == key]
        return same or [e for e in self.equipment if e["item_normalized"] == key]


@dataclass
class Check:
    id: str
    rider_item_id: str | None
    requirement_label: str
    status: str
    venue_value: str | None
    reason: str
    category: str
    item_normalized: str
    qty: int


# (requirement, venue equipment of the same category) → (venue item, justification) or None. P1 (RID-09).
Proposer = Callable[[dict, list[dict]], tuple[dict, str] | None]


def _m(x: float) -> str:
    return f"{x:g}".replace(".", ",")


def _dims(w: float, d: float) -> str:
    return f"{_m(w)} × {_m(d)} m"


def _with(item: dict, status: str, reason: str, venue_value: str | None) -> Check:
    return Check(str(uuid.uuid4()), item.get("id"), item["item"], status, venue_value, reason, item["category"],
                 item["item_normalized"], item["qty"])


def _stage(item: dict, venue: Venue) -> Check:
    spec = item.get("spec") or {}
    if venue.stage is None:
        return _with(item, "yellow", NOT_MENTIONED, None)
    w, d = venue.stage
    value = _dims(w, d)
    if not spec:
        return _with(item, "green", f"scena are {value}", value)
    need = _dims(spec["min_w_m"], spec["min_d_m"])
    if w >= spec["min_w_m"] and d >= spec["min_d_m"]:
        return _with(item, "green", f"scena are {value} (minimum {need})", value)
    return _with(item, "red", f"scena are {value}, sub minimul de {need}", value)


def _riser(item: dict, venue: Venue) -> Check:
    spec = item.get("spec") or {}
    risers = [e for e in venue.equipment if e["category"] == "riser"]
    if not risers:
        return _with(item, "yellow", NOT_MENTIONED, None)
    sized = [e for e in risers if e.get("spec")]
    if not sized:
        return _with(item, "yellow", "praticabilul sălii nu are dimensiuni în fișă, de confirmat",
                     f"{sum(e['qty'] for e in risers)}")
    best = max(sized, key=lambda e: (e["spec"]["w_m"] * e["spec"]["d_m"]))
    value = _dims(best["spec"]["w_m"], best["spec"]["d_m"])
    if not spec:
        return _with(item, "green", f"sala are un praticabil de {value}", value)
    need = _dims(spec["min_w_m"], spec["min_d_m"])
    if any(e["spec"]["w_m"] >= spec["min_w_m"] and e["spec"]["d_m"] >= spec["min_d_m"] for e in sized):
        return _with(item, "green", f"sala are un praticabil de {value} (minimum {need})", value)
    return _with(item, "red", f"praticabilul sălii are {value}, sub minimul de {need}", value)


def _power(item: dict, venue: Venue) -> Check:
    if venue.power_32a is None:
        return _with(item, "yellow", NOT_MENTIONED, None)
    have, need = venue.power_32a, item["qty"]
    side = f" ({item['notes']})" if item.get("notes") else ""
    if have >= need:
        return _with(item, "green", f"sala are {have} circuite de 32 A, rider-ul cere {need}{side}", str(have))
    return _with(item, "red", f"sala are {have} circuite de 32 A, rider-ul cere {need}{side}", str(have))


def _equipment(item: dict, venue: Venue, propose: Proposer | None) -> Check:
    key, need, cat = item["item_normalized"], item["qty"], item["category"]
    have = sum(e["qty"] for e in venue.find(cat, key))
    if have >= need:
        return _with(item, "green", f"sala are {have}, rider-ul cere {need}", str(have))
    for alt in equivalents().get(key, []):
        found = venue.find(cat, alt)
        if found and sum(e["qty"] for e in found) >= need:
            e = found[0]
            return _with(item, "yellow", f"echivalent, de confirmat: sala are {e['item']} ({sum(x['qty'] for x in found)})",
                         f"{e['item']} × {sum(x['qty'] for x in found)}")
    if have == 0 and propose and cat in venue.categories:
        proposal = propose(item, [e for e in venue.equipment if e["category"] == cat])
        if proposal:
            e, why = proposal
            # 21 §5.2: a match proposed by the LLM gives at most yellow, never green
            return _with(item, "yellow", f"potrivire propusă, de confirmat: {e['item']} ({why})", f"{e['item']} × {e['qty']}")
    if cat == "di":
        missing = need - have
        verb = "lipsește 1, se poate aduce de trupă" if missing == 1 else f"lipsesc {missing}, se pot aduce de trupă"
        return _with(item, "yellow", f"sala are {have} din {need}: {verb}", str(have))
    if cat not in venue.categories:
        return _with(item, "yellow", NOT_MENTIONED, None)
    if have == 0:
        return _with(item, "red", f"sala nu are {item['item']} (rider-ul cere {need})", "0")
    return _with(item, "red", f"sala are {have}, rider-ul cere {need}", str(have))


def check_item(item: dict, venue: Venue, propose: Proposer | None = None) -> Check:
    if item.get("brought_by_band"):
        return _with(item, "green", BAND, None)
    if not venue.has_sheet:
        return _with(item, "yellow", NO_SHEET, None)
    if item["category"] == "stage":
        return _stage(item, venue)
    if item["category"] == "riser":
        return _riser(item, venue)
    if item["category"] == "power":
        return _power(item, venue)
    return _equipment(item, venue, propose)


def audit(items: list[dict], venue: Venue, propose: Proposer | None = None) -> list[Check]:
    """One check per checkable requirement, in the rider's order."""
    for it in items:
        it.setdefault("item_normalized", normalize(it["item"]))
    return [check_item(it, venue, propose) for it in items if it["category"] not in NOT_CHECKED]


def counts(checks: list[Check]) -> dict:
    out = {"green": 0, "yellow": 0, "red": 0}
    for c in checks:
        out[c.status] += 1
    return out


# --------------------------------------------------------------------------------------------- the job (DB)
def load_venue(conn, venue_id: str) -> Venue:
    name, w, d, power = conn.execute(
        "SELECT name, stage_width_m, stage_depth_m, power_32a_circuits FROM venues WHERE id = %s", (venue_id,)).fetchone()
    rows = conn.execute("SELECT category, item, item_normalized, qty, spec FROM venue_equipment WHERE venue_id = %s"
                        " ORDER BY created_at, id", (venue_id,)).fetchall()
    equipment = [{"category": r[0], "item": r[1], "item_normalized": normalize(r[1]) or r[2], "qty": r[3],
                  "spec": r[4]} for r in rows]
    stage = (float(w), float(d)) if w is not None and d is not None else None
    return Venue(name, stage, power, equipment)


def load_items(conn, rider_id: str) -> list[dict]:
    rows = conn.execute(
        "SELECT id, category, item, item_normalized, qty, channel, spec, brought_by_band, notes, source_page, raw_text"
        " FROM rider_items WHERE rider_id = %s ORDER BY source_page NULLS LAST, category, item", (rider_id,)).fetchall()
    keys = ("id", "category", "item", "item_normalized", "qty", "channel", "spec", "brought_by_band", "notes",
            "source_page", "raw_text")
    return [{**dict(zip(keys, r)), "id": str(r[0])} for r in rows]


def run(conn, rider_id: str, concert_id: str, venue_id: str, propose: Proposer | None = None) -> str:
    """Compares, draws the plan and stores `rider_audits` + `rider_checks`. Returns the audit id."""
    import json

    from jsonschema import Draft202012Validator
    from psycopg.types.json import Jsonb

    from rider import stage_plot
    from rider.normalize import contracts_dir

    items = load_items(conn, rider_id)
    venue = load_venue(conn, venue_id)
    checks = audit(items, venue, propose)
    stage_spec = next((i.get("spec") for i in items if i["category"] == "stage" and i.get("spec")), None)
    plot = stage_plot.build(items, checks, venue.stage,
                            min_stage=(stage_spec["min_w_m"], stage_spec["min_d_m"]) if stage_spec else None)
    schema = json.loads((contracts_dir() / "json" / "stage_plot.schema.json").read_text(encoding="utf-8"))
    Draft202012Validator(schema, format_checker=Draft202012Validator.FORMAT_CHECKER).validate(plot)
    with conn.transaction():
        audit_id = conn.execute(
            "INSERT INTO rider_audits (rider_id, concert_id, venue_id, status, counts, stage_plot)"
            " VALUES (%s, %s, %s, 'done', %s, %s) RETURNING id",
            (rider_id, concert_id, venue_id, Jsonb(counts(checks)), Jsonb(plot))).fetchone()[0]
        for c in checks:
            conn.execute("INSERT INTO rider_checks (id, audit_id, rider_item_id, requirement_label, status, venue_value,"
                         " reason) VALUES (%s, %s, %s, %s, %s, %s, %s)",
                         (c.id, audit_id, c.rider_item_id, c.requirement_label, c.status, c.venue_value, c.reason))
    return str(audit_id)


def record_failure(conn, rider_id: str, concert_id: str, venue_id: str, error: str) -> str:
    return str(conn.execute("INSERT INTO rider_audits (rider_id, concert_id, venue_id, status, error)"
                            " VALUES (%s, %s, %s, 'failed', %s) RETURNING id",
                            (rider_id, concert_id, venue_id, error[:500])).fetchone()[0])

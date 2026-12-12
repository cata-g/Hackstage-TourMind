"""The stage plot (21 §5.3, #36): the standard band template, placed on the venue's stage, coloured by the checks.

y = 0 is the audience edge and x = 0 is stage left, from the musicians' point of view (stage_plot.schema.json).
Positions are fractions of the stage, so the same template fits any stage. Each element takes the most severe
status of its checks; a monitor counts one by one: with 4 wedges in the venue and 5 asked, only `mon5` is red.
"""
from __future__ import annotations

import re

from rider.audit import SEVERITY, Check

DEFAULT_STAGE = (10.0, 6.0)
# id, kind, label, x, y (fractions), the musician whose source rows link to it
MUSICIANS = [
    ("drums", "drums", "Tobe", 0.5, 0.74),
    ("keys", "keys", "Clape", 0.2, 0.7),
    ("playback", "di", "Playback", 0.34, 0.84),
    ("bass", "bass", "Bas", 0.22, 0.42),
    ("vox", "vocal", "Voce", 0.5, 0.16),
    ("bv", "vocal", "Backing vocals", 0.34, 0.2),
    ("guitar", "guitar", "Chitară", 0.78, 0.42),
]
# which musician a source row belongs to (the rows of the input list and the backline)
ROLE_WORDS = [
    ("vox", r"lead\s*voc|\bvox\b|lead\s*singer|voce\s+principal"),
    ("bv", r"backing|\bbv\b|cor\b"),
    ("drums", r"kick|snare|\btom|hi-?hat|overhead|\bdrum|cinel|cymbal|throne|\boh\b"),
    ("bass", r"\bbass\b|\bbas\b"),
    ("keys", r"\bkeys?\b|keyboard|synth|clap|piano|nord|moog"),
    ("guitar", r"guitar|chitar|\bgtr\b|pedalboard"),
    ("playback", r"playback|\btracks?\b|laptop"),
]
# monitors in front of each musician (mon1 = lead vocal … mon5 = drums), as in the 21 §5.3 example
MONITOR_SPOTS = [(0.5, 0.04), (0.78, 0.28), (0.22, 0.28), (0.2, 0.56), (0.5, 0.56), (0.66, 0.28), (0.34, 0.04),
                 (0.8, 0.6)]


def _roles(text: str) -> set[str]:
    rows = [r for r in (text or "").split(" / ") if r]
    found: set[str] = set()
    for row in rows:
        for role, pattern in ROLE_WORDS:
            if re.search(pattern, row, re.I):
                found.add(role)
                break  # one musician per row: "Backing vocals" is not also the lead vocal
    return found


def _worst(statuses: list[str]) -> str | None:
    return max(statuses, key=SEVERITY.__getitem__) if statuses else None


def _unit_status(check: Check, n: int) -> str:
    """The status of the n-th piece (1-based): the pieces the venue has are green when the shortage is the problem."""
    if check.status == "red" and check.venue_value and check.venue_value.isdigit() and n <= int(check.venue_value):
        return "green"
    return check.status


def build(items: list[dict], checks: list[Check], stage: tuple[float, float] | None, *, min_stage=None) -> dict:
    """`items` are the rider items (with `id`, `raw_text`), `checks` the audit; `stage` the venue's (width, depth)."""
    width, depth = stage or min_stage or DEFAULT_STAGE
    by_item = {c.rider_item_id: c for c in checks}
    linked: dict[str, list[Check]] = {m[0]: [] for m in MUSICIANS}
    by_key: dict[str, Check] = {}
    for it in items:
        check = by_item.get(it.get("id"))
        if check is None:
            continue
        by_key.setdefault(it["item_normalized"], check)
        if it["category"] in ("mic", "di", "backline"):
            text = it.get("raw_text") or it["item"]
            for role in _roles(text if it["category"] != "backline" else it["item"]):
                linked[role].append(check)
        if it["category"] == "riser":
            linked["drums"].append(check)

    def place(fx: float, fy: float) -> tuple[float, float]:
        return round(fx * width, 1), round(fy * depth, 1)

    elements = []

    def add(id_: str, kind: str, label: str, fx: float, fy: float, checks_: list[Check], status: str | None = None):
        x, y = place(fx, fy)
        elements.append({"id": id_, "kind": kind, "label": label, "x_m": x, "y_m": y,
                         "status": status if status is not None else _worst([c.status for c in checks_]),
                         "check_ids": [c.id for c in checks_]})

    riser = by_key.get("praticabil")
    for id_, kind, label, fx, fy in MUSICIANS:
        if id_ == "drums" and riser is not None:
            spec = next((i.get("spec") for i in items if i["item_normalized"] == "praticabil"), None) or {}
            if spec:
                label = f"Tobe (praticabil {spec['min_w_m']:g}×{spec['min_d_m']:g} m)".replace(".", ",")
        add(id_, kind, label, fx, fy, linked[id_])

    wedge = by_key.get("wedge")
    if wedge is not None:
        for n in range(1, min(wedge.qty, len(MONITOR_SPOTS)) + 1):
            fx, fy = MONITOR_SPOTS[n - 1]
            add(f"mon{n}", "monitor", f"Monitor {n}", fx, fy, [wedge], _unit_status(wedge, n))
    sidefill = by_key.get("sidefill")
    if sidefill is not None:
        for n, (id_, fx, label) in enumerate([("sidefill-l", 0.03, "Sidefill stânga"),
                                             ("sidefill-r", 0.97, "Sidefill dreapta")][:max(1, min(sidefill.qty, 2))], 1):
            add(id_, "monitor", label, fx, 0.45, [sidefill], _unit_status(sidefill, n))
    drumfill = by_key.get("drumfill")
    if drumfill is not None:
        add("drumfill", "monitor", "Drum fill", 0.66, 0.8, [drumfill])
    power = by_key.get("32acee")
    if power is not None:
        notes = next((i.get("notes") or "" for i in items if i["item_normalized"] == "32acee"), "")
        right = "right" in notes.lower() or "dreapta" in notes.lower()
        add("power-sr" if right else "power-sl", "power",
            f"32 A · {'dreapta' if right else 'stânga'} scenei", 0.95 if right else 0.05, 0.92, [power])
    scena = by_key.get("scena")
    if scena is not None:
        add("stage", "other", "Scena", 0.0, 0.0, [scena])
    return {"stage": {"width_m": float(width), "depth_m": float(depth)}, "elements": elements}

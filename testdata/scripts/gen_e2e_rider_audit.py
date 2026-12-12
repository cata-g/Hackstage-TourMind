"""Writes apps/web/e2e/rider-cluj.json: the `GET /api/rider-audits/{id}` answer for Cluj, made by the real code.

The 24 requirements of expected/rider_items.json, the Hala Someș sheet (testdata/venues/hala-somes.json), then
`rider.audit.audit` and `rider.stage_plot.build`, as `rider_audit` does (#36); the email is the fixed template
(`rider.email.template`, #37). The ids are fixed so the specs can name them. Run it again when the rules change:

    .venv/bin/python testdata/scripts/gen_e2e_rider_audit.py
"""
import json
import sys
import uuid
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "services" / "worker"), str(ROOT / "packages" / "llm"), str(ROOT)]

from rider.audit import SEVERITY, Venue, audit  # noqa: E402
from rider.email import EmailInput, subject, template  # noqa: E402
from rider.normalize import normalize  # noqa: E402
from rider.stage_plot import build  # noqa: E402
from tests.support.rider_data import RAW_TEXT, expected_items, venue_sheet  # noqa: E402

# the names as written in rider_artistx_2027.pdf (expected/rider_items.json keeps only the normalized key)
NAMES = {"shurebeta91a": "Shure Beta 91A", "shuresm57": "Shure SM57", "shuresm81": "Shure SM81", "diactiv": "Active DI",
         "shureksm9": "Shure KSM9", "shuresm58": "Shure SM58", "wedge": "Wedge", "sidefill": "Sidefill",
         "drumfill": "Drum fill", "iem": "In-ear system", "scena": "Stage", "praticabil": "Drum riser",
         "32acee": "32A CEE"}
NS = uuid.UUID("6f1c1e1e-0000-4000-8000-000000000000")


def main() -> None:
    items = []
    for it in expected_items()["items"]:
        items.append({**it, "id": str(uuid.uuid5(NS, it["id"])), "item": it.get("item") or NAMES[it["item_normalized"]],
                      "item_normalized": it.get("item_normalized") or normalize(it["item"]),
                      "raw_text": RAW_TEXT.get(it["id"])})
    v = venue_sheet("hala-somes")
    venue = Venue(v["name"], (v["stage"]["width_m"], v["stage"]["depth_m"]), v["power_32a_circuits"],
                  [{**e, "item_normalized": normalize(e["item"])} for e in v["equipment"]])
    checks = audit(items, venue)
    for n, c in enumerate(checks):
        c.id = str(uuid.uuid5(NS, f"check-{n}"))
    plot = build(items, checks, venue.stage)
    by_id = {it["id"]: it for it in items}
    rows = [{"id": c.id, "rider_item_id": c.rider_item_id, "label": c.requirement_label, "status": c.status,
             "venue_value": c.venue_value, "reason": c.reason, "resolved_at": None, "resolved_note": None,
             "category": c.category, "item_normalized": c.item_normalized, "qty": c.qty,
             "source_page": by_id[c.rider_item_id]["source_page"], "brought_by_band": by_id[c.rider_item_id]["brought_by_band"]}
            for c in checks]
    rows.sort(key=lambda r: -SEVERITY[r["status"]])
    counts = {s: sum(1 for c in checks if c.status == s) for s in ("green", "yellow", "red")}
    data = EmailInput("Artist X", "Cluj-Napoca", "Hala Someș", date(2027, 2, 27), "ro", v["contact"]["name"],
                      "Tour Manager", True)
    for r in rows:
        c = {"label": r["label"], "qty": r["qty"], "item_normalized": r["item_normalized"], "reason": r["reason"],
             "venue_value": r["venue_value"]}
        if r["brought_by_band"]:
            data.band.append(c)
        elif r["status"] != "green":
            getattr(data, r["status"]).append(c)
    out = {
        "_source": "testdata/scripts/gen_e2e_rider_audit.py (rider.audit + rider.stage_plot + rider.email.template)",
        "status": "done", "error": None, "counts": counts, "stage_plot": plot, "created_at": "2027-02-10T10:00:00+02:00",
        "venue": {"name": v["name"], "city": v["city"]},
        "checks": rows,
        "email": {"to_email": v["contact"]["email"], "subject": subject(data), "body": template(data), "status": "draft"},
    }
    path = ROOT / "apps" / "web" / "e2e" / "rider-cluj.json"
    path.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(path.relative_to(ROOT), counts)


if __name__ == "__main__":
    main()

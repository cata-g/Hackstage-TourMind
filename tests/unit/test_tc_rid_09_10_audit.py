"""#36 · the rule-based comparison and the stage plot without a database (21 §5.2-5.3, T21 §2).

TC-RID-09: the order of the rules (brought by the band wins; a proposed match is at most yellow).
TC-RID-10: hospitality and other are listed, never checked. Also: a venue without a sheet, nothing the venue has
in sufficient quantity is red (for the 4 test venues), monitors counted one by one, the side of the power.
"""
import uuid

import pytest

from rider.audit import BAND, NO_SHEET, Venue, audit, counts
from rider.normalize import normalize
from rider.stage_plot import build
from tests.support.rider_data import RAW_TEXT, TOUR_VENUES, expected_items, venue_sheet


def _items():
    out = []
    for it in expected_items()["items"]:
        out.append({**it, "item": it.get("item") or it["item_normalized"], "id": str(uuid.uuid4()),
                    "raw_text": RAW_TEXT.get(it["id"])})
    return out


def _venue(ref: str) -> Venue:
    v = venue_sheet(ref)
    return Venue(v["name"], (v["stage"]["width_m"], v["stage"]["depth_m"]), v["power_32a_circuits"],
                 [{**e, "item_normalized": normalize(e["item"])} for e in v["equipment"]])


def _req(item, category="mic", qty=1, band=False, **kw):
    return {"id": str(uuid.uuid4()), "category": category, "item": item, "item_normalized": normalize(item),
            "qty": qty, "brought_by_band": band, "spec": None, **kw}


def test_tc_rid_09_brought_by_the_band_is_green_even_if_the_venue_lacks_it():
    (check,) = audit([_req("Shure SM81", qty=3, band=True)], _venue("hala-somes"))
    assert (check.status, check.reason) == ("green", BAND)


def test_tc_rid_09_a_proposed_match_is_at_most_yellow():
    """RID-09 (P1): the LLM may propose a venue item for an unknown name; the result is never green."""
    def propose(req, same_category):
        sm58 = next(e for e in same_category if e["item_normalized"] == "shuresm58")
        return sm58, "microfon dinamic de voce, similar"
    (check,) = audit([_req("Sennheiser e935")], _venue("hala-somes"), propose)
    assert check.status == "yellow" and "potrivire propusă" in check.reason
    (without,) = audit([_req("Sennheiser e935")], _venue("hala-somes"))
    assert without.status == "red"  # no proposal: the venue has microphones, but not this one


def test_tc_rid_10_hospitality_and_other_are_listed_but_not_checked():
    items = _items() + [_req("Catering for 12", category="hospitality"), _req("Towels", category="other", qty=10)]
    checks = audit(items, _venue("hala-somes"))
    assert len(checks) == 24 and counts(checks) == {"green": 20, "yellow": 2, "red": 2}
    assert not {c.category for c in checks} & {"hospitality", "other"}


def test_venue_without_a_sheet_is_all_yellow():
    """21 §10: everything to confirm (the band's own items stay green)."""
    checks = audit(_items(), Venue("sala concertului live", None, None, []))
    assert {c.status for c in checks if not c.reason == BAND} == {"yellow"}
    assert all(c.reason in (BAND, NO_SHEET) for c in checks)


@pytest.mark.parametrize("ref", TOUR_VENUES)
def test_nothing_the_venue_has_enough_of_is_red(ref):
    venue = _venue(ref)
    for check in audit(_items(), venue):
        if check.status == "red" and check.category not in ("stage", "riser", "power"):
            assert int(check.venue_value) < check.qty, check


def test_monitors_count_one_by_one_and_the_power_side():
    items = _items()
    checks = audit(items, _venue("hala-somes"))
    plot = build(items, checks, (12, 7))
    status = {e["id"]: e["status"] for e in plot["elements"]}
    assert [status[f"mon{n}"] for n in range(1, 6)] == ["green"] * 4 + ["red"]
    power = next(e for e in plot["elements"] if e["kind"] == "power")
    assert power["id"] == "power-sl" and power["x_m"] < 1  # stage left, x = 0 (21 §5.3)
    for it in items:
        if it["item_normalized"] == "32acee":
            it["notes"] = "stage right"
    assert any(e["id"] == "power-sr" for e in build(items, checks, (12, 7))["elements"])


def test_every_element_has_the_worst_status_of_its_checks():
    items = _items()
    checks = {c.id: c for c in audit(items, _venue("clubul-bega"))}
    for e in build(items, list(checks.values()), (9, 5))["elements"]:
        if e["kind"] == "monitor":
            continue  # counted one by one
        worst = max((checks[i].status for i in e["check_ids"]), key=["green", "yellow", "red"].index, default=None)
        assert e["status"] == worst, e

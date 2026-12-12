"""TC-TMM-12 · TMM-06: one answer crafted to break each of V1-V7; V1-V6 are blocking, V7 only a warning, each with
the slot or the media concerned (11 §7.4)."""
import pytest

from tests.support.montage_inputs import ana_input, mini_input, pick, tour_input
from worker.montage.fallback import rule_based
from worker.montage.validate import allowed_effects, validate


def rules_of(report):
    return {v.rule for v in report.violations}


def two_cands(*slots):
    """Slots with a video `a<slot>` (media A) and a video `b<slot>` (media B) to choose from."""
    return {s: [{"cand": f"a{s}", "media": "A"}, {"cand": f"b{s}", "media": "B"}] for s in slots}


def test_a_valid_answer_has_no_violations():
    inp = mini_input(["verse"] * 3, two_cands(0, 1, 2))
    report = validate(inp, pick(inp, {0: ("a0", "none"), 1: ("b1", "zoom_in"), 2: ("a2", "zoom_out")}))
    assert report.ok and report.violations == [] and report.skipped == []


# ---- V1 ----------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("name,choices,slot", [
    ("missing slot", {0: ("a0", "none"), 2: ("a2", "none")}, 1),
    ("candidate not in the slot's list", {0: ("a0", "none"), 1: ("a0", "none"), 2: ("a2", "none")}, 1),
    ("slot outside the grid", {0: ("a0", "none"), 1: ("a1", "none"), 2: ("a2", "none"), 7: ("a2", "none")}, 7),
])
def test_v1_blocking_with_the_slot(name, choices, slot):
    inp = mini_input(["verse"] * 3, two_cands(0, 1, 2))
    report = validate(inp, pick(inp, choices))
    v1 = [v for v in report.blocking if v.rule == "V1"]
    assert v1 and v1[0].slot == slot, name
    assert not report.ok


def test_v1_two_choices_for_one_slot():
    inp = mini_input(["verse"] * 2, two_cands(0, 1))
    out = {"assignments": [{"slot": 0, "cand": "a0", "effect": "none"}, {"slot": 0, "cand": "b0", "effect": "none"},
                           {"slot": 1, "cand": "a1", "effect": "none"}]}
    v1 = [v for v in validate(inp, out).blocking if v.rule == "V1"]
    assert [v.slot for v in v1] == [0]


# ---- V2 ----------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("cand_type,section,effect,allowed", [
    ("video", "verse", "none", True), ("video", "verse", "zoom_in", True), ("video", "verse", "zoom_out", True),
    ("video", "verse", "flash", False), ("video", "chorus", "flash", True), ("video", "verse", "ken_burns", False),
    ("video", "chorus", "photo_dump", False), ("video", "chorus", "speed_ramp", False),
    ("photo", "verse", "ken_burns", True), ("photo", "verse", "photo_dump", False),
    ("photo", "chorus", "photo_dump", True), ("photo", "chorus", "zoom_in", False), ("photo", "chorus", "parallax", False),
])
def test_v2_effects_by_type_and_section(cand_type, section, effect, allowed):
    assert (effect in allowed_effects(cand_type, section)) is allowed
    inp = mini_input([section], {0: [{"cand": "x", "media": "A", "type": cand_type}]}, photo_share=1.0)
    report = validate(inp, pick(inp, {0: ("x", effect)}))
    assert ("V2" not in rules_of(report)) is allowed
    if not allowed:
        v2 = [v for v in report.blocking if v.rule == "V2"]
        assert v2[0].slot == 0 and v2[0].media == "A"


# ---- V3 ----------------------------------------------------------------------------------------------------
def fan_input(n=5, own_min=0.6, own_media_per_slot=True):
    cands = {}
    for s in range(n):
        cands[s] = [{"cand": f"o{s}", "media": f"own{s % 2}", "own": True}, {"cand": f"x{s}", "media": f"other{s}"}]
    return mini_input(["verse"] * n, cands, mode="fan", output="personal_clip", own_share_min=own_min)


def test_v3_share_below_minimum_is_blocking_with_a_slot():
    inp = fan_input()
    out = pick(inp, {0: ("o0", "none"), 1: ("x1", "none"), 2: ("x2", "none"), 3: ("x3", "none"), 4: ("x4", "none")})
    v3 = [v for v in validate(inp, out).blocking if v.rule == "V3"]
    assert len(v3) == 1 and v3[0].slot in (1, 2, 3, 4) and "20%" in v3[0].message


def test_v3_meeting_the_share_passes():
    inp = fan_input()
    out = pick(inp, {0: ("o0", "none"), 1: ("o1", "none"), 2: ("o2", "none"), 3: ("x3", "none"), 4: ("x4", "none")})
    assert "V3" not in rules_of(validate(inp, out))  # 60% exactly


def test_v3_all_usable_own_media_used_is_enough_even_below_the_share():
    """11 §5.1: with little material of their own, "all the fan's usable frames go in" replaces the 60% rule."""
    cands = {s: [{"cand": f"x{s}", "media": f"other{s}"}] for s in range(10)}
    cands[3].append({"cand": "mine", "media": "own-only", "own": True})
    inp = mini_input(["verse"] * 10, cands, mode="fan", output="personal_clip", own_share_min=0.6)
    out = pick(inp, {s: ((f"x{s}" if s != 3 else "mine"), "none") for s in range(10)})
    assert "V3" not in rules_of(validate(inp, out))
    skipped = pick(inp, {s: (f"x{s}", "none") for s in range(10)})
    assert "V3" in rules_of(validate(inp, skipped))


def test_v3_is_only_for_mode_fan():
    inp = mini_input(["verse"] * 2, {s: [{"cand": f"x{s}", "media": "m", "own": True}] for s in range(2)},
                     own_share_min=0.6)  # mode tour: no V3
    assert "V3" not in rules_of(validate(inp, pick(inp, {0: ("x0", "none"), 1: ("x1", "none")})))


# ---- V4 ----------------------------------------------------------------------------------------------------
def test_v4_media_in_too_many_shots_is_blocking_with_the_media():
    inp = mini_input(["verse"] * 7, {s: [{"cand": f"a{s}", "media": "A"}, {"cand": f"b{s}", "media": f"B{s}"}]
                                      for s in range(7)})
    out = pick(inp, {s: ((f"a{s}" if s % 2 == 0 else f"b{s}"), "none") for s in range(7)})  # A at 0, 2, 4, 6
    v4 = [v for v in validate(inp, out).blocking if v.rule == "V4"]
    assert len(v4) == 1 and v4[0].media == "A" and v4[0].slot == 6  # the fourth shot is the one too many


def test_v4_consecutive_slots_with_the_same_frame_are_one_shot():
    cands = {s: [{"cand": "long", "media": "A"}, {"cand": f"b{s}", "media": f"B{s}"}] for s in range(6)}
    inp = mini_input(["verse"] * 6, cands, max_uses=1)
    one_shot = pick(inp, {s: ("long", "none") for s in range(6)})
    assert "V4" not in rules_of(validate(inp, one_shot))
    split = pick(inp, {0: ("long", "none"), 1: ("long", "none"), 2: ("b2", "none"), 3: ("long", "none"),
                       4: ("b4", "none"), 5: ("b5", "none")})
    assert "V4" in rules_of(validate(inp, split))  # the second run of "long" is a new shot


def test_v4_aftermovie_limit_is_two_from_the_rules():
    cands = {s: [{"cand": f"a{s}", "media": "A"}, {"cand": f"b{s}", "media": f"B{s}"}] for s in range(5)}
    inp = mini_input(["verse"] * 5, cands, output="aftermovie", max_uses=2)
    out = pick(inp, {0: ("a0", "none"), 1: ("b1", "none"), 2: ("a2", "none"), 3: ("b3", "none"), 4: ("a4", "none")})
    assert "V4" in rules_of(validate(inp, out, participants={}))


# ---- V5 ----------------------------------------------------------------------------------------------------
def aftermovie_input():
    """10 slots; slots 0-4 offer participants p0-p4 and slots 5-9 offer p5-p9: ten participants exist in all."""
    cands = {s: [{"cand": f"p{(s // 5) * 5 + k}@{s}", "media": f"m{(s // 5) * 5 + k}"} for k in range(5)]
             for s in range(10)}
    return mini_input(["verse"] * 10, cands, output="aftermovie", max_uses=10)


PEOPLE = {f"m{k}": f"person{k}" for k in range(10)}


def by_k(inp, ks):
    """The candidate k (0-4 in the slot's list) for each slot."""
    return pick(inp, {s: (inp["candidates"][str(s)][ks[s]]["cand"], "none") for s in range(10)})


def test_v5_too_few_participants_is_blocking():
    inp = aftermovie_input()
    report = validate(inp, by_k(inp, [0] * 10), participants=PEOPLE)  # only p0 and p5
    v5 = [v for v in report.blocking if v.rule == "V5"]
    assert v5 and "2 participanți" in v5[0].message and "minimum 8" in v5[0].message
    assert v5[0].slot is not None  # a slot where somebody not used yet was available


def test_v5_boundary_is_min_of_8_and_the_available_participants():
    inp = aftermovie_input()
    seven = by_k(inp, [0, 1, 2, 3, 4, 0, 1, 0, 0, 0])  # p0-p4 and p5, p6
    eight = by_k(inp, [0, 1, 2, 3, 4, 0, 1, 2, 0, 0])  # ... and p7
    assert "V5" in rules_of(validate(inp, seven, participants=PEOPLE))
    assert "V5" not in rules_of(validate(inp, eight, participants=PEOPLE))
    five_available = mini_input(["verse"] * 5, {s: [{"cand": f"p{k}@{s}", "media": f"m{k}"} for k in range(5)]
                                                for s in range(5)}, output="aftermovie", max_uses=10)
    every_one = pick(five_available, {s: (f"p{s}@{s}", "none") for s in range(5)})
    assert "V5" not in rules_of(validate(five_available, every_one, participants=PEOPLE))  # min(8, 5) = 5


def test_v5_is_reported_as_skipped_without_the_participant_map():
    inp = aftermovie_input()
    report = validate(inp, by_k(inp, [0] * 10))
    assert report.skipped and report.skipped[0].startswith("V5") and "V5" not in rules_of(report)


def test_v5_reels_need_two_participants_when_they_exist():
    cands = {s: [{"cand": f"a{s}", "media": "A"}, {"cand": f"b{s}", "media": "B"}] for s in range(4)}
    inp = mini_input(["chorus"] * 4, cands, output="reel")
    people = {"A": "one", "B": "two"}
    assert "V5" in rules_of(validate(inp, pick(inp, {s: (f"a{s}", "none") for s in range(4)}), participants=people))
    assert "V5" not in rules_of(validate(inp, pick(inp, {0: ("a0", "none"), 1: ("b1", "none"), 2: ("a2", "none"),
                                                         3: ("b3", "none")}), participants=people))
    only_one = mini_input(["chorus"] * 2, {s: [{"cand": f"a{s}", "media": "A"}] for s in range(2)}, output="reel")
    assert "V5" not in rules_of(validate(only_one, pick(only_one, {0: ("a0", "none"), 1: ("a1", "none")}),
                                         participants={"A": "one"}))  # only one exists: nothing to require


# ---- V6 ----------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("photos,share_max,ok", [(1, 0.2, True), (2, 0.2, False), (3, 0.3, False), (1, 0.3, True)])
def test_v6_photo_share(photos, share_max, ok):
    cands = {s: [{"cand": f"v{s}", "media": f"V{s}"}, {"cand": f"p{s}", "media": f"P{s}", "type": "photo"}]
             for s in range(5)}
    inp = mini_input(["verse"] * 5, cands, photo_share=share_max)
    out = pick(inp, {s: ((f"p{s}", "ken_burns") if s < photos else (f"v{s}", "none")) for s in range(5)})
    report = validate(inp, out)
    assert ("V6" not in rules_of(report)) is ok
    if not ok:
        assert [v.slot for v in report.blocking if v.rule == "V6"] == [0]


# ---- V7 (warning) ------------------------------------------------------------------------------------------
def test_v7_is_only_a_warning_with_the_slot():
    cands = {s: [{"cand": f"c{s}", "media": f"M{s}", "shot": "crowd"}] for s in range(5)}
    inp = mini_input(["verse"] * 5, cands)
    report = validate(inp, pick(inp, {s: (f"c{s}", "none") for s in range(5)}))
    assert report.ok  # nothing blocking
    assert [(v.rule, v.severity, v.slot) for v in report.violations] == [("V7", "warning", 3)]
    assert report.errors() == []  # a warning is never sent back to the model as an error
    three = mini_input(["verse"] * 3, {s: [{"cand": f"c{s}", "media": f"M{s}", "shot": "crowd"}] for s in range(3)})
    assert validate(three, pick(three, {s: (f"c{s}", "none") for s in range(3)})).violations == []


def test_the_report_is_json_for_edl_validation():
    inp = mini_input(["verse"] * 2, two_cands(0, 1))
    report = validate(inp, pick(inp, {0: ("a0", "flash")}))
    data = report.to_json()
    assert data["ok"] is False and {v["rule"] for v in data["blocking"]} == {"V1", "V2"}
    assert all({"rule", "severity", "slot", "media", "message"} <= v.keys() for v in data["blocking"])


def test_the_rule_based_answer_passes_every_blocking_rule_on_the_realistic_inputs():
    inp, owner = ana_input()
    out, report = rule_based(inp)
    assert report.ok, report.errors()
    aft, people = tour_input()
    out, report = rule_based(aft, participants=people)
    assert report.ok, report.errors()

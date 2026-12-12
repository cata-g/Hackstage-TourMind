"""Slots nobody covers (`candidates` has no entry: the graph reports them in `uncovered_slots`, #26).

Decision: they are not asked of the model, are no violation, stay gaps in the EDL (later shots keep their real place on
the clock so sound and picture stay together) and are listed in `validation.uncovered_slots`.
"""
import json

import pytest
from llm import FakeLLM, schema_errors

from tests.support.montage_inputs import CHORUS_START_T, ana_input, mini_input, pick, uid
from montage.director import direct, load_schema
from montage.edl import EdlContext, build_edl, slot_seconds
from montage.fallback import rule_based
from montage.validate import covered_slots, uncovered_slots, validate

HOLE = (6, 7)


@pytest.fixture
def holed():
    inp, people = ana_input()
    for s in HOLE:
        del inp["candidates"][str(s)]
    return inp, people


def ctx(inp):
    offsets = {c["media"]: CHORUS_START_T - 100.0 for cs in inp["candidates"].values() for c in cs}
    return EdlContext(concert_id=uid("concert"), target={"width": 1080, "height": 1920, "fps": 30},
                      audio={"source": "studio", "key": "reference/x.wav", "start_s": 0.0, "duration_s": 38.7},
                      concert_offset_s=offsets)


def test_the_helpers_split_the_grid(holed):
    inp, _ = holed
    assert uncovered_slots(inp) == list(HOLE) and covered_slots(inp) == [s for s in range(20) if s not in HOLE]


def test_the_rule_based_variant_skips_them_and_meets_the_rules(holed):
    inp, people = holed
    out, report = rule_based(inp, participants=people)
    assert [a["slot"] for a in out["assignments"]] == [s for s in range(20) if s not in HOLE]
    assert report.ok and report.uncovered_slots == list(HOLE)


def test_the_model_is_not_asked_about_them_and_is_not_blamed_for_them(holed):
    inp, people = holed
    answer = rule_based(inp, participants=people)[0]
    llm = FakeLLM(answer)
    result = direct(inp, llm, participants=people)
    assert (result.fallback_used, result.attempts) == (False, 1)
    asked = json.loads(llm.prompts[0].split("```json\n")[1].split("\n```")[0])
    assert [s["slot"] for s in asked["slots"]] == [s for s in range(20) if s not in HOLE]
    assert result.report.to_json()["uncovered_slots"] == list(HOLE)


def test_choosing_something_in_an_uncovered_slot_is_a_v1_violation(holed):
    inp, people = holed
    answer = rule_based(inp, participants=people)[0]
    answer["assignments"].append({"slot": 6, "cand": "c_ana1", "effect": "none"})
    v1 = [v for v in validate(inp, answer, participants=people).blocking if v.rule == "V1"]
    assert [v.slot for v in v1] == [6]


def test_the_edl_keeps_a_gap_and_the_shots_after_it_keep_their_real_place(holed):
    inp, people = holed
    record = build_edl(inp, direct(inp, None, participants=people), ctx(inp))
    assert schema_errors(record.json, load_schema("edl")) == []
    shots = record.json["shots"]
    assert not {s for shot in shots for s in shot["slots"]} & set(HOLE)
    before = [s for s in shots if s["slots"][-1] < HOLE[0]]
    after = [s for s in shots if s["slots"][0] > HOLE[1]]
    assert before and after
    gap = after[0]["start_s"] - (before[-1]["start_s"] + before[-1]["duration_s"])
    assert gap == pytest.approx(sum(slot_seconds(inp, inp["slots"][s]) for s in HOLE), abs=0.01)
    # a shot after the hole starts where its first slot starts on the grid, as if nothing were missing
    first = after[0]["slots"][0]
    assert after[0]["start_s"] == pytest.approx(sum(slot_seconds(inp, inp["slots"][s]) for s in range(first)), abs=0.01)
    assert record.validation["uncovered_slots"] == list(HOLE)


def test_a_hole_breaks_a_shot_even_when_the_same_frame_is_chosen_on_both_sides():
    cands = {s: [{"cand": "long", "media": "A"}] for s in (0, 1, 3, 4)}  # nothing at slot 2
    inp = mini_input(["chorus"] * 5, cands)
    for s in inp["slots"]:
        s["concert_t"] = [100.0 + 2 * s["slot"], 102.0 + 2 * s["slot"]]
    result = direct(inp, FakeLLM(pick(inp, {s: ("long", "none") for s in (0, 1, 3, 4)})))
    record = build_edl(inp, result, EdlContext(concert_id=uid("c"), target={"width": 1, "height": 1, "fps": 1},
                                               audio={"source": "studio", "key": "k", "start_s": 0, "duration_s": 10},
                                               concert_offset_s={"A": 90.0}))
    assert [(s["slots"], s["start_s"], s["duration_s"]) for s in record.json["shots"]] == [
        ([0, 1], 0.0, 4.0), ([3, 4], 6.0, 4.0)]


def test_a_grid_with_no_candidates_at_all_is_an_error():
    inp = mini_input(["verse"] * 2, {0: [{"cand": "a", "media": "A"}]})
    inp["candidates"] = {}
    with pytest.raises(ValueError, match="nothing to direct"):
        direct(inp, None)

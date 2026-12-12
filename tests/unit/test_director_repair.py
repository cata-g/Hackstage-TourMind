"""The director repairs the model's bookkeeping mistakes instead of throwing the answer away (prompt director_v2):
a candidate of another slot, a missing slot, a forbidden effect, too many photo beats. Seen on real footage with
claude-haiku-5-5, which picked from neighbouring slots and put photos on 57% of an aftermovie."""
from llm import FakeLLM

from tests.support.montage_inputs import ana_input, tour_input
from montage.director import build_prompt, direct
from montage.fallback import repair_answer, rule_based
from montage.validate import candidates_by_slot, validate


def test_a_candidate_from_another_slot_becomes_the_same_media_in_this_slot():
    inp, people = ana_input()
    good = rule_based(inp, participants=people)[0]
    by_slot = candidates_by_slot(inp)
    slots = sorted(by_slot)
    # slot 1 gets an id that exists only in another slot's list (real candidates are numbered per slot: c1, c2, ...)
    foreign = next(c for s in slots[2:] for c in by_slot[s].values() if c["cand"] not in by_slot[slots[1]])
    wrong = {"assignments": [dict(a) for a in good["assignments"]]}
    wrong["assignments"][1]["cand"] = foreign["cand"]
    media0 = foreign["media"]
    assert not validate(inp, wrong, participants=people).ok
    fixed = repair_answer(inp, wrong, participants=people)
    assert validate(inp, fixed, participants=people).ok
    chosen1 = by_slot[slots[1]][fixed["assignments"][1]["cand"]]["media"]
    if media0 in {c["media"] for c in by_slot[slots[1]].values()}:
        assert chosen1 == media0  # the model's intent is kept


def test_valid_choices_and_their_effects_are_kept():
    inp, people = ana_input()
    good = rule_based(inp, participants=people)[0]
    assert repair_answer(inp, good, participants=people)["assignments"] == good["assignments"]


def test_a_broken_answer_is_used_after_repair_with_one_call_only():
    inp, people = ana_input()
    good = rule_based(inp, participants=people)[0]
    broken = {"assignments": good["assignments"][:-1] + [{**good["assignments"][-1], "effect": "parallax"}],
              "notes": "ales de model"}
    llm = FakeLLM(broken)
    result = direct(inp, llm, participants=people)
    assert (result.fallback_used, result.attempts, len(llm.calls)) == (False, 1, 1)
    assert result.report.ok and result.repaired and result.output["notes"] == "ales de model"


def test_too_many_photos_are_traded_for_video():
    inp, people = tour_input()
    by_slot = candidates_by_slot(inp)
    if not any(c["type"] == "photo" for cands in by_slot.values() for c in cands.values()):
        return  # the fixture has no photo candidates
    photos_first = {"assignments": [
        {"slot": s, "cand": min(by_slot[s].values(), key=lambda c: c["type"] != "photo")["cand"], "effect": "none"}
        for s in sorted(by_slot)]}
    fixed = repair_answer(inp, photos_first, participants=people)
    assert not [v for v in validate(inp, fixed, participants=people).blocking if v.rule == "V6"]


def test_the_prompt_states_the_budget_in_beats():
    inp, _ = tour_input()
    prompt = build_prompt(inp)
    total = sum(s["beats"] for s in inp["slots"])
    assert f"{total} bătăi în total" in prompt
    assert f"cel mult {int(total * inp['rules']['photo_share_max'])} bătăi" in prompt
    assert "{" + "photo_beats_max}" not in prompt

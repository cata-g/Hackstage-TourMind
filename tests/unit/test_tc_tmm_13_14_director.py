"""TC-TMM-13, TC-TMM-14 · TMM-05, TMM-06, TMM-07: the director with the model, the retry with feedback and the
rule-based variant (11 §4, §7, §8). The model is always FakeLLM."""
import json
import time

import pytest
from llm import FakeLLM

from tests.support.montage_inputs import ana_input, mini_input, tour_input
from montage.director import PROMPT_VERSION, DirectorResult, build_prompt, direct
from montage.fallback import rule_based
from montage.validate import validate


@pytest.fixture(scope="module")
def ana():
    return ana_input()


def good_answer(inp, participants=None):
    return rule_based(inp, participants=participants)[0]


def break_v1(inp):
    out = good_answer(inp)
    return {"assignments": out["assignments"][:-1]}  # the last slot has no choice


def effects(out):
    return {a["effect"] for a in out["assignments"]}


# ---- the model's answer is accepted when it passes ---------------------------------------------------------
def test_a_valid_answer_from_the_model_is_used_as_it_is(ana):
    inp, people = ana
    answer = good_answer(inp)
    llm = FakeLLM(answer)
    result = direct(inp, llm, participants=people)
    assert isinstance(result, DirectorResult)
    assert (result.fallback_used, result.attempts, result.model) == (False, 1, "FakeLLM")
    assert result.output["assignments"] == answer["assignments"] and result.report.ok
    assert result.prompt_version == PROMPT_VERSION == llm.calls[0]["prompt_version"]


def test_the_prompt_carries_the_ids_only_and_the_rules(ana):
    inp, _ = ana
    prompt = build_prompt(inp)
    assert json.dumps(inp, ensure_ascii=False, separators=(",", ":")) in prompt
    assert "personal" in prompt  # the output kind is explained in Romanian
    assert "Răspunzi doar cu JSON" in prompt and "{input_json}" not in prompt and "{output_description}" not in prompt
    assert "@" not in prompt  # no emails: the input holds ids only


def test_the_answer_may_come_in_any_slot_order(ana):
    inp, _ = ana
    answer = good_answer(inp)
    shuffled = {"assignments": list(reversed(answer["assignments"]))}
    result = direct(inp, FakeLLM(shuffled))
    assert [a["slot"] for a in result.output["assignments"]] == list(range(20)) and not result.fallback_used


# ---- retry with the errors as feedback ---------------------------------------------------------------------
def test_a_rule_break_is_repaired_in_code_without_a_second_call(ana):
    """director_v2: bookkeeping breaks (here a missing slot, V1) are fixed in code; the model's other picks stay."""
    inp, people = ana
    llm = FakeLLM(break_v1(inp), good_answer(inp))
    result = direct(inp, llm, participants=people)
    assert (result.fallback_used, result.attempts, len(llm.calls)) == (False, 1, 1)
    assert result.report.ok and any(e.startswith("V1 (slotul 19)") for e in result.repaired)
    assert result.output["assignments"][:19] == break_v1(inp)["assignments"]


def test_a_schema_break_is_retried_once_with_the_errors_and_then_accepted(ana):
    inp, people = ana
    llm = FakeLLM({"assignments": [{"slot": 0, "cand": "x"}]}, good_answer(inp))  # no effect: not the schema
    result = direct(inp, llm, participants=people)
    assert (result.fallback_used, result.attempts, len(llm.calls)) == (False, 2, 2)
    assert "Răspunsul anterior a fost respins" not in llm.prompts[0] and "Răspunsul anterior a fost respins" in llm.prompts[1]


def test_warnings_do_not_make_the_model_retry(ana):
    inp, _ = ana
    answer = good_answer(inp)
    assert validate(inp, answer).warnings  # the rule-based answer has V7 warnings on this input
    llm = FakeLLM(answer)
    assert direct(inp, llm).attempts == 1 and len(llm.calls) == 1


# ---- TC-TMM-13 ---------------------------------------------------------------------------------------------
def test_tc_tmm_13_invalid_twice_means_one_retry_then_the_rule_based_variant(ana):
    inp, people = ana
    llm = FakeLLM.invalid(2)  # not JSON, twice
    result = direct(inp, llm, participants=people)
    assert len(llm.calls) == 2  # exactly one retry, never a third call
    assert "Răspunsul anterior a fost respins" in llm.prompts[1] and "JSON invalid" in llm.prompts[1]
    assert result.fallback_used is True and result.attempts == 2 and result.model is None
    assert result.report.ok and result.output["assignments"] == good_answer(inp, people)["assignments"]
    assert result.report.to_json()["ok"] is True


def test_tc_tmm_13_a_schema_break_twice_also_falls_back(ana):
    inp, people = ana
    wrong = {"assignments": [{"slot": 0, "cand": "x"}]}
    llm = FakeLLM(wrong, wrong)
    result = direct(inp, llm, participants=people)
    assert (result.fallback_used, result.attempts, len(llm.calls)) == (True, 2, 2)
    assert result.report.ok and len(result.output["assignments"]) == 20


def test_an_answer_that_breaks_the_schema_is_rejected_like_any_other(ana):
    inp, _ = ana
    wrong = {"assignments": [{"slot": 0, "cand": "x"}]}  # no effect
    llm = FakeLLM(wrong, good_answer(inp))
    result = direct(inp, llm)
    assert result.attempts == 2 and not result.fallback_used and "schema" in llm.prompts[1]


def test_an_unavailable_model_goes_straight_to_the_rule_based_variant(ana):
    inp, people = ana
    llm = FakeLLM.unavailable("timeout")
    result = direct(inp, llm, participants=people)
    assert (result.fallback_used, result.attempts, len(llm.calls)) == (True, 1, 1)  # no retry: it would wait again
    assert result.errors == [["LLM indisponibil: timeout"]] and result.report.ok


def test_without_a_model_the_rule_based_variant_answers(ana):
    inp, people = ana
    result = direct(inp, None, participants=people)
    assert (result.fallback_used, result.attempts, result.model) == (True, 0, None) and result.report.ok


def test_rules_passed_to_direct_override_the_inputs_rules():
    inp, people = tour_input("aftermovie")
    loose = direct(inp, None, participants=people, rules={"max_uses_per_media": 99})
    assert loose.report.ok
    strict = direct(inp, FakeLLM(good_answer(inp, people)), participants=people, rules={"photo_share_max": 0.0})
    assert strict.report.ok  # no photos in this input: nothing to break


def test_an_invalid_director_input_is_a_bug_and_raises():
    inp, _ = ana_input()
    inp["candidates"]["0"] = inp["candidates"]["0"] * 2  # more than 5 candidates
    with pytest.raises(ValueError, match="director input invalid"):
        direct(inp, FakeLLM())


# ---- TC-TMM-14 ---------------------------------------------------------------------------------------------
def realistic_inputs():
    ana, ana_people = ana_input()
    aft, aft_people = tour_input("aftermovie")
    reel, reel_people = tour_input("reel", 8, 14)
    return [("ana", ana, ana_people), ("aftermovie", aft, aft_people), ("reel", reel, reel_people)]


@pytest.mark.parametrize("name,inp,people", realistic_inputs(), ids=lambda v: v if isinstance(v, str) else "")
def test_tc_tmm_14_rule_based_is_identical_fast_and_meets_v3_to_v6(name, inp, people):
    runs, timings = [], []
    for _ in range(3):
        started = time.perf_counter()
        out, report = rule_based(inp, participants=people)
        timings.append(time.perf_counter() - started)
        runs.append(json.dumps(out, sort_keys=True))
        assert report.ok, report.errors()
        assert not [v for v in report.blocking if v.rule in ("V3", "V4", "V5", "V6")]
    assert len(set(runs)) == 1  # the same answer every time
    assert max(timings) < 1.0


def test_tc_tmm_14_rule_based_on_the_inputs_of_the_validation_tests():
    cands = {s: [{"cand": f"a{s}", "media": "A", "quality": 0.9}, {"cand": f"b{s}", "media": f"B{s}"}]
             for s in range(7)}
    inp = mini_input(["verse"] * 7, cands, max_uses=2)
    first = rule_based(inp)[0]
    assert all(rule_based(inp)[0] == first for _ in range(3))
    assert validate(inp, first).ok


def test_rule_based_scales_to_30_slots_with_5_candidates_each():
    inp, people = tour_input("aftermovie", 20, 30)
    assert all(len(c) == 5 for c in inp["candidates"].values()) and len(inp["slots"]) == 30
    started = time.perf_counter()
    out, report = rule_based(inp, participants=people)
    assert time.perf_counter() - started < 1.0 and report.ok, report.errors()


@pytest.mark.parametrize("seed", range(30))
def test_rule_based_meets_the_rules_on_many_personal_clips(seed):
    inp, people = ana_input(seed)
    out, report = rule_based(inp, participants=people)
    assert report.ok, f"seed {seed}: {report.errors()}"
    assert effects(out) <= {"none", "ken_burns"}  # the effects it uses are always allowed (V2)


def test_when_the_rules_cannot_be_met_the_report_says_so_instead_of_pretending():
    """10 participants and at most 2 shots per media: 20 shots for 24 slots, V4 cannot hold."""
    inp, people = tour_input("aftermovie", 10, 24)
    out, report = rule_based(inp, participants=people)
    assert len(out["assignments"]) == 24  # a montage is still made
    assert not report.ok and {v.rule for v in report.blocking} == {"V4"}
    assert report.to_json()["ok"] is False and report.to_json()["blocking"][0]["media"]


def test_rule_based_without_the_participant_map_skips_v5_visibly():
    inp, _ = tour_input("aftermovie")
    out, report = rule_based(inp)
    assert report.skipped and report.skipped[0].startswith("V5")


# ---- TC-TMM-11 (the real model) ----------------------------------------------------------------------------
@pytest.mark.llm
def test_tc_tmm_11_real_model_passes_validation_without_retry_in_4_of_5_runs():
    """`make eval`: the real model on Ana's input, 5 times, no retry allowed. Not run in CI (needs credentials)."""
    from llm import client_from_env

    llm = client_from_env()
    if llm is None:
        pytest.skip("no LLM credentials (LLM_API_KEY or DEMO_MODE=1)")
    inp, people = ana_input()
    accepted = 0
    for _ in range(5):
        result = direct(inp, llm, participants=people, max_attempts=1)
        accepted += int(not result.fallback_used and result.report.ok)
    assert accepted >= 4, f"only {accepted} of 5 runs passed V1-V6 without a retry"

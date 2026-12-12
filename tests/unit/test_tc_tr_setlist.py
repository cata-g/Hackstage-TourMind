"""#44: the setlist proposal (23 §8). Data from date-de-test/D01 §1 and D04 §1 (Cluj reactions)."""
import copy
from datetime import date

import pytest
from llm import FakeLLM

from radar import setlist as sl
from tests.support.radar_data import CLUJ_REACTIONS, SONGS

BRASOV_ID = "00000000-0000-4000-8000-000000000044"

# 23 §8, the case study proposal for Brașov
CASE_STUDY = {
    "target_concert_id": BRASOV_ID, "data_basis": "1 concert (Cluj, date demonstrative)",
    "previous_setlist": ["inceput", "drumul", "neon", "ploaie", "fara-harta", "scrisoare", "liniste", "foc", "ecou",
                         "oras", "valuri", "doi", "ultimul-tren", "acasa"],
    "setlist": ["inceput", "drumul", "neon", "ploaie", "fara-harta", "scrisoare", "foc", "ecou", "oras", "liniste",
                "valuri", "doi", "ultimul-tren", "acasa"],
    "changes": [
        {"song": "foc", "from": 8, "to": 7, "reason": "Scrisoare (0,33) și Liniște (0,29) au fost cele mai slabe "
                                                     "momente, una după alta. Foc (0,81) rupe golul."},
        {"song": "ecou", "from": 9, "to": 8, "reason": "Momentul serii la Cluj (media 0,88), adus cu o poziție mai devreme."},
        {"song": "oras", "from": 10, "to": 9, "reason": "Ritmată (0,66), ține energia după Ecou."},
        {"song": "liniste", "from": 7, "to": 10, "reason": "Păstrată, ca pauză acustică între piese ritmate, nu în blocul lent."},
    ],
}


def make_ctx(reactions=CLUJ_REACTIONS, played=("Cluj",), songs=SONGS) -> sl.SetlistContext:
    scores = sl.weighted_scores([(ref, mean, n_users, False) for ref, (mean, n_users, _) in reactions.items()])
    return sl.SetlistContext(
        target_concert_id=BRASOV_ID, city="Brașov", date=date(2027, 3, 20), tour_name="Ecou", artist_name="Artist X",
        songs=tuple(sl.Song(position=i, ref=ref, title=title, tempo=tempo, is_encore=ref == "acasa",
                            score=scores.get(ref, (None, 0))[0], n_concerts=scores.get(ref, (None, 0))[1])
                    for i, (ref, title, tempo) in enumerate(songs, start=1)),
        played=played, demo_data=True)


def _order(*moves):
    order = list(CASE_STUDY["previous_setlist"])
    for i, j in moves:
        order[i - 1], order[j - 1] = order[j - 1], order[i - 1]
    return order


def test_data_basis_and_weighted_scores():
    ctx = make_ctx()
    assert ctx.data_basis == "1 concert (Cluj, date demonstrative)"
    assert ctx.by_ref()["ecou"].score == pytest.approx(0.88) and ctx.by_ref()["ecou"].n_concerts == 1
    two = sl.weighted_scores([("foc", 0.81, 27, False), ("foc", 0.5, 3, False), ("foc", 0.1, 50, True),
                              ("liniste", None, 3, False)])
    assert two["foc"] == (pytest.approx((0.81 * 27 + 0.5 * 3) / 30), 2)
    assert "liniste" not in two  # "fără date"


def test_tc_tr_10_case_study_passes():
    assert sl.check_proposal(make_ctx(), CASE_STUDY) == []


@pytest.mark.parametrize("rule, order", [
    (1, _order()[:-1]),                                                    # a song removed
    (1, _order()[:-1] + ["inceput"]),                                      # a song duplicated
    (2, _order((13, 14))),                                                 # encore not last
    (3, _order((1, 2))),                                                   # opener moved
    (4, _order((5, 4))[:3] + ["fara-harta", "ploaie", "scrisoare", "liniste"] + _order()[7:]),  # three slow
    (5, _order((2, 3), (8, 10), (11, 12))),                                # 6 songs move
])
def test_tc_tr_10_each_rule_is_enforced(rule, order):
    assert rule in {v.rule for v in sl.check_rules(make_ctx().songs, order)}


def test_tc_tr_10_rule_6_songs_without_data_do_not_move():
    reactions = {k: v for k, v in CLUJ_REACTIONS.items() if k != "valuri"}
    violations = sl.check_rules(make_ctx(reactions).songs, _order((11, 12)))
    assert [v.rule for v in violations] == [6]


def test_tc_tr_10_changes_and_numbers_must_match_the_data():
    wrong_from = copy.deepcopy(CASE_STUDY)
    wrong_from["changes"][0]["from"] = 9
    invented = copy.deepcopy(CASE_STUDY)
    invented["changes"][1]["reason"] = "Ecou (0,93) a fost momentul serii."
    missing = copy.deepcopy(CASE_STUDY)
    del missing["changes"][3]
    assert any("foc" in v.message for v in sl.check_proposal(make_ctx(), wrong_from))
    assert any("0,93" in v.message for v in sl.check_proposal(make_ctx(), invented))
    assert any("liniste" in v.message for v in sl.check_proposal(make_ctx(), missing))
    assert sl.unknown_numbers("Foc (0,81), 81%, poziția 7, 1 concert", make_ctx()) == []
    assert sl.unknown_numbers("Foc (0,77)", make_ctx()) == ["0,77"]  # 0,71 would pass: it is Doi


def test_tc_tr_11_rule_based_variant_on_cluj():
    ctx = make_ctx()
    proposal = sl.rule_based(ctx)
    assert proposal["setlist"][6] == "ecou" and proposal["setlist"][8] == "liniste"  # Liniște 7 ↔ Ecou 9
    assert {(c["song"], c["from"], c["to"]) for c in proposal["changes"]} == {("ecou", 9, 7), ("liniste", 7, 9)}
    i, j = proposal["setlist"].index("scrisoare"), proposal["setlist"].index("liniste")
    assert abs(i - j) > 1  # Scrisoare and Liniște no longer next to each other
    assert sl.check_proposal(ctx, proposal) == []  # 6 rules, consistent changes, numbers from the data
    assert proposal["previous_setlist"] == CASE_STUDY["previous_setlist"]


def test_rule_based_without_slow_block_changes_nothing():
    songs = [(r, t, "up" if r == "liniste" else tempo) for r, t, tempo in SONGS]
    proposal = sl.rule_based(make_ctx(songs=songs))
    assert proposal["setlist"] == proposal["previous_setlist"] and proposal["changes"] == []


def test_tc_tr_12_encore_broken_twice_falls_back_to_rules():
    bad = copy.deepcopy(CASE_STUDY)
    bad["setlist"] = _order((13, 14))
    bad["changes"] = [{"song": "acasa", "from": 14, "to": 13, "reason": "Acasă (0,90) mai devreme."},
                      {"song": "ultimul-tren", "from": 13, "to": 14, "reason": "Ultimul tren (0,64) la final."}]
    llm = FakeLLM(bad, bad)
    result = sl.propose_setlist(make_ctx(), llm)
    assert (result.source, result.attempts, len(llm.prompts)) == ("rules", 2, 2)
    assert "Regula 2" in llm.prompts[1] and "Regula 2" not in llm.prompts[0]  # the retry carries the errors
    assert result.proposal == sl.rule_based(make_ctx())


def test_llm_proposal_accepted_and_facts_set_by_code():
    answer = copy.deepcopy(CASE_STUDY)
    answer["data_basis"] = "invented"
    result = sl.propose_setlist(make_ctx(), FakeLLM(answer))
    assert (result.source, result.attempts) == ("llm", 1)
    assert result.proposal["data_basis"] == "1 concert (Cluj, date demonstrative)"
    assert result.proposal["setlist"] == CASE_STUDY["setlist"]


def test_llm_second_attempt_fixes_it():
    result = sl.propose_setlist(make_ctx(), FakeLLM({"setlist": "broken"}, CASE_STUDY))
    assert (result.source, result.attempts) == ("llm", 2) and result.errors[0][0].startswith("schema")


def test_llm_unavailable_goes_straight_to_rules():
    llm = FakeLLM.unavailable()
    result = sl.propose_setlist(make_ctx(), llm)
    assert (result.source, result.attempts, len(llm.prompts)) == ("rules", 1, 1)
    assert result.errors == [["LLM indisponibil: timeout"]]


def test_recorded_answer_is_accepted():
    result = sl.propose_setlist(make_ctx(), FakeLLM.recorded("tr_setlist_brasov"))
    assert (result.source, result.attempts) == ("llm", 1) and result.proposal["setlist"] == CASE_STUDY["setlist"]


def test_broken_json_then_rules():
    result = sl.propose_setlist(make_ctx(), FakeLLM.invalid(times=2))
    assert (result.source, result.attempts) == ("rules", 2) and result.errors[1][0].startswith("JSON invalid")


def test_no_llm_configured_uses_the_rules():
    result = sl.propose_setlist(make_ctx(), None)
    assert (result.source, result.attempts, result.proposal) == ("rules", 0, sl.rule_based(make_ctx()))


def test_tc_tr_18_no_played_concert_is_inactive():
    llm = FakeLLM()
    result = sl.propose_setlist(make_ctx(reactions={}, played=()), llm)
    assert (result.status, result.proposal, result.message) == ("inactive", None, "Primul concert nu are încă date")
    assert llm.prompts == []


def test_prompt_has_the_data_and_the_rules():
    prompt = sl.build_prompt(make_ctx())
    assert '"ref": "liniste"' in prompt and '"score": 0.29' in prompt and "Brașov" in prompt
    assert "1 concert (Cluj, date demonstrative)" in prompt and "Cel mult 4 piese" in prompt

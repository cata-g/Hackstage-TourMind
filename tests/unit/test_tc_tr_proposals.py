"""#45: the promotion post (23 §9). Expected values from 23 §9 and T23 §4 (case study, 2027-02-28)."""
from datetime import date

import pytest
from llm import FakeLLM

from radar import proposals as pr

BRASOV = "00000000-0000-4000-8000-000000000045"
TEASER = "00000000-0000-4000-8000-0000000000aa"
SOURCE = "00000000-0000-4000-8000-0000000000bb"
CASE_CAPTION = "Așa a sunat Clujul la «Ecou». Brașov, pe 20 martie e rândul vostru. Bilete în bio."


def make_ctx(**over) -> pr.PostContext:
    values = dict(target_concert_id=BRASOV, city="Brașov", date=date(2027, 3, 20), timezone="Europe/Bucharest",
                  tour_name="Ecou", artist_name="Artist X", artist_tone="cald, direct, energic", capacity=1000,
                  sold_to_date=400, days_before=20, today=date(2027, 2, 28), teaser_render_id=TEASER,
                  source_concert_id=SOURCE, source_city="Cluj")
    return pr.PostContext(**{**values, **over})


def answer(caption=CASE_CAPTION, hashtags=("#ArtistX", "#Ecou", "#Brasov")):
    return {"caption": caption, "hashtags": list(hashtags)}


def model_answer(caption=CASE_CAPTION, **over):
    """A whole answer, as the model gives it under the schema (it copies the facts; code sets them again)."""
    return {**make_ctx().facts(), **answer(caption), **over}


def test_tc_tr_14_slot_date_and_hashtags():
    assert pr.next_post_slot(date(2027, 2, 28), "Europe/Bucharest") == "2027-03-02T19:00:00+02:00"  # Sunday → Tuesday
    assert pr.next_post_slot(date(2027, 3, 2), "Europe/Bucharest") == "2027-03-03T19:00:00+02:00"  # the day after
    assert pr.next_post_slot(date(2027, 3, 4), "Europe/Bucharest") == "2027-03-09T19:00:00+02:00"  # Thu → next Tue
    assert pr.ro_date(date(2027, 3, 20)) == "20 martie"
    assert (pr.hashtag("Brașov"), pr.hashtag("Artist X"), pr.hashtag("Cluj-Napoca")) == ("#Brasov", "#ArtistX", "#ClujNapoca")


def test_tc_tr_14_case_study_caption_passes():
    ctx = make_ctx()
    proposal = {**answer(), **ctx.facts()}
    assert pr.check_post(ctx, proposal) == []
    assert proposal["proposed_at"] == "2027-03-02T19:00:00+02:00"
    assert proposal["platforms"] == ["instagram_reels", "tiktok"]
    assert proposal["targeting_note"] == "Promovează în zona Brașov." and proposal["note"] is None


@pytest.mark.parametrize("caption, error", [
    ("Așa a sunat Clujul. Pe 20 martie e rândul vostru. Bilete în bio.", "Brașov"),
    ("Așa a sunat Clujul. Brașov, ne vedem curând. Bilete în bio.", "20 martie"),
    ("Brașov, 20 martie: ultimele bilete! Bilete în bio.", "ultimele bilete"),
    ("Brașov, 20 martie: 3000 de fani te așteaptă. Bilete în bio.", "3000"),
    ("Brașov, 20 martie #Ecou. Bilete în bio.", "hashtags"),
])
def test_tc_tr_14_checks_reject(caption, error):
    ctx = make_ctx()
    errors = pr.check_post(ctx, {**answer(caption), **ctx.facts()})
    assert errors and any(error in e for e in errors), errors


def test_tc_tr_14_length_and_hashtag_limits():
    ctx = make_ctx()
    too_long = "Brașov, pe 20 martie. " + "x" * 140
    assert any("150" in e or "maxLength" in e or "long" in e for e in pr.check_post(ctx, {**answer(too_long), **ctx.facts()}))
    six = [f"#T{i}" for i in range(6)]
    assert pr.check_post(ctx, {**answer(hashtags=six), **ctx.facts()})


def test_scarcity_claim_is_allowed_when_the_data_supports_it():
    ctx = make_ctx(sold_to_date=950)
    assert pr.check_post(ctx, {**answer("Brașov, 20 martie: ultimele bilete! Bilete în bio."), **ctx.facts()}) == []


def test_llm_answer_used_and_facts_set_by_code():
    llm = FakeLLM(model_answer(proposed_at="2030-01-01T00:00:00+00:00", teaser_render_id=None))
    result = pr.propose_post(make_ctx(), llm)
    assert (result.source, result.attempts) == ("llm", 1)
    assert result.proposal["proposed_at"] == "2027-03-02T19:00:00+02:00" and result.proposal["teaser_render_id"] == TEASER
    assert "Brașov" in llm.prompts[0] and "20 martie" in llm.prompts[0] and "cald, direct, energic" in llm.prompts[0]


def test_tc_tr_15_bad_twice_then_template():
    bad = model_answer("Ultimele bilete pentru concert! Bilete în bio.")
    llm = FakeLLM(bad, bad)
    result = pr.propose_post(make_ctx(), llm)
    assert (result.source, result.attempts) == ("template", 2)
    assert "ultimele bilete" in llm.prompts[1]  # the retry carries the errors
    assert pr.check_post(make_ctx(), result.proposal) == []


def test_template_variants_pass_the_checks():
    for ctx in (make_ctx(), make_ctx(teaser_render_id=None, source_concert_id=None, source_city=None)):
        proposal = pr.template_post(ctx)
        assert pr.check_post(ctx, proposal) == [], proposal
    no_teaser = pr.template_post(make_ctx(teaser_render_id=None, source_concert_id=None, source_city=None))
    assert no_teaser["note"] == "fără teaser" and no_teaser["teaser_render_id"] is None
    assert pr.template_post(make_ctx())["caption"] == "Așa a sunat Cluj. Brașov, pe 20 martie e rândul vostru. Bilete în bio."


def test_llm_unavailable_uses_the_template():
    result = pr.propose_post(make_ctx(), FakeLLM.unavailable())
    assert (result.source, result.attempts) == ("template", 1)


def test_recorded_answer_is_accepted():
    result = pr.propose_post(make_ctx(), FakeLLM.recorded("tr_post_brasov"))
    assert (result.source, result.attempts) == ("llm", 1) and result.proposal["caption"] == CASE_CAPTION


def test_numbers_not_in_the_data_are_rejected():
    errors = pr.check_post(make_ctx(), {**answer("Brașov, 20 martie: 40% vândut, 1.200 de fani. Bilete în bio."),
                                        **make_ctx().facts()})
    assert errors == ["Numere care nu sunt în date: 1.200."]  # 40% is sold_to_date / capacity

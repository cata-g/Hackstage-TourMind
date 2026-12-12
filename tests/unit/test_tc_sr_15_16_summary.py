"""TC-SR-15, TC-SR-16 · SR-09: the LLM summary is checked by code and falls back to the template (20 §6).

FakeLLM only; the real model is TC-SR-17 (make eval)."""
import time

from llm import FakeLLM, check_numbers
from reports.summary import MAX_WORDS, PROMPT_VERSION, TEMPLATE, check_summary, facts, summarize
from reports.template import template_summary
from tests.support.report_data import cluj_report

GOOD = ("Date demonstrative: la Hala Someș, Cluj-Napoca, s-au vândut 1.200 de bilete din 1.200. Momentul serii a "
        "fost refrenul piesei Ecou, cu reacția 0,96; Acasă (0,90) și Foc (0,81) au urmat. Liniște și Scrisoare au "
        "fost cele mai slabe, cântate una după alta. Probleme: circuitul de 32 A la 15:40 și monitorul 3 la 16:42. "
        "Recomandare: separați Liniște și Scrisoare în setlist.")
# T20 suggests „0,71” for Ecou, but in D04 0,71 is the mean of „Doi”: a number check cannot tell whose number it
# is, so it would (rightly) pass. 0,67 exists nowhere in the Cluj JSON.
WRONG = GOOD.replace("Ecou, cu reacția 0,96", "Ecou, cu reacția 0,67")


def test_tc_sr_15_wrong_number_twice_retry_with_the_number_then_template():
    report = cluj_report()
    fake = FakeLLM({"summary": WRONG}, {"summary": WRONG})
    result = summarize(report, fake)
    assert result.model == TEMPLATE and result.attempts == 2
    assert result.text == template_summary(report)
    assert "0,67" not in fake.prompts[0] and "0,67" in fake.prompts[1]  # the retry lists the wrong number
    assert "Numere care nu există în JSON: 0,67" in fake.prompts[1]
    assert check_numbers(result.text, facts(report)) == []
    assert {c["prompt_version"] for c in fake.calls} == {PROMPT_VERSION}


def test_tc_sr_15_wrong_then_right_keeps_the_llm_text():
    result = summarize(cluj_report(), FakeLLM({"summary": WRONG}, {"summary": GOOD}))
    assert (result.text, result.model, result.attempts) == (GOOD, "FakeLLM", 2)


def test_tc_sr_16_unavailable_llm_gives_the_template_without_waiting():
    report = cluj_report()
    fake = FakeLLM.unavailable()
    started = time.monotonic()
    result = summarize(report, fake)
    assert time.monotonic() - started < 1
    assert (result.text, result.model, len(fake.calls)) == (template_summary(report), TEMPLATE, 1)


def test_no_llm_configured_gives_the_template():
    report = cluj_report()
    assert (summarize(report, None).text, summarize(report, None).model) == (template_summary(report), TEMPLATE)


def test_summary_checks_words_and_one_recommendation():
    report = cluj_report()
    assert check_summary(GOOD, report) == []
    long = " ".join(["cuvânt"] * (MAX_WORDS + 1))
    assert check_summary(long, report) == [f"Rezumatul are {MAX_WORDS + 1} de cuvinte; limita e {MAX_WORDS}."]
    two = GOOD + " Recomandare: mutați Foc la final."
    assert check_summary(two, report) == ["Scrie o singură recomandare."]


def test_a_real_number_of_another_song_passes_the_number_check():
    """0,71 is Doi's mean (D04): allowed, the check is on numbers, not on which song they belong to."""
    assert check_summary(GOOD.replace("0,96", "0,71"), cluj_report()) == []


def test_the_concert_id_digits_are_not_allowed_numbers():
    report = cluj_report()  # its id is 00000000-0000-4000-8000-000000000002
    assert check_summary("Bilete: 4000.", report) == ["Numere care nu există în JSON: 4000. Folosește doar "
                                                      "numerele din JSON."]
    assert report["concert"]["id"] not in summarize(report, FakeLLM({"summary": GOOD})).text
    fake = FakeLLM({"summary": GOOD})
    summarize(report, fake)
    assert report["concert"]["id"] not in fake.prompts[0]

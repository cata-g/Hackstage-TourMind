"""TC-SR-17 (L) · SR-09: the real model writes the Cluj summary 5 times (make eval).

Every final summary: at most 120 words, Romanian, only numbers from the JSON, at most one recommendation.
In at least 4 of the 5 runs the template must not be needed. The result goes in the PR as "x din 5".
"""
import pytest
from llm import check_numbers, client_from_env

from reports.summary import MAX_WORDS, RECOMMENDATION, TEMPLATE, facts, summarize
from tests.support.report_data import cluj_report

pytestmark = pytest.mark.llm
RUNS = 5
ROMANIAN = ("ă", "â", "î", "ș", "ț")


def test_tc_sr_17_real_model_summaries():
    llm = client_from_env()
    if llm is None:
        pytest.skip("no LLM credentials: set LLM_API_KEY in .env (make eval)")
    report = cluj_report()
    from_model = 0
    for run in range(1, RUNS + 1):
        result = summarize(report, llm)
        text = result.text
        print(f"\n--- run {run} ({result.model}, {result.attempts} call(s)) ---\n{text}")
        assert len(text.split()) <= MAX_WORDS
        assert check_numbers(text, facts(report)) == []
        assert text.count(RECOMMENDATION) <= 1
        assert any(ch in text.lower() for ch in ROMANIAN)
        from_model += result.model != TEMPLATE
    print(f"\nTC-SR-17: {from_model} din {RUNS} fără șablon")
    assert from_model >= 4

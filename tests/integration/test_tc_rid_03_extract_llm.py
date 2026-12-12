"""TC-RID-03 (L) · RID-02: the real model structures the test rider 3 times (make eval).

Every run, after merging, must give exactly the 24 requirements of expected/rider_items.json (D02 §2 matching
rule), from the model itself: a run where the rules had to take over counts as a failure.
"""
import pytest
from llm import client_from_env

from rider.extract import extract
from tests.support.rider_data import RIDER_PDF, mismatches

pytestmark = pytest.mark.llm
RUNS = 3


def test_tc_rid_03_real_model_extracts_the_24_requirements():
    llm = client_from_env()
    if llm is None:
        pytest.skip("no LLM credentials: set LLM_API_KEY in .env (make eval)")
    passed = 0
    for run in range(1, RUNS + 1):
        result = extract(RIDER_PDF.read_bytes(), llm)
        problems = mismatches(result.items)
        source = result.extraction["source"]
        print(f"\n--- run {run}: {source}, {len(result.items)} requirements; {result.extraction['message']}")
        for p in problems:
            print("   ", p)
        passed += source == "llm" and not problems
    print(f"\nTC-RID-03: {passed} din {RUNS} cu cele 24 de cerințe")
    assert passed == RUNS

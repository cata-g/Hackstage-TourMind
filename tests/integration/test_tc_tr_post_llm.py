"""TC-TR-15 (L, T23 §4): the promotion post for Brașov with the real model, 5 runs. Only `make eval` runs it.

Case study, 2027-02-28: Brașov has 40% sold, 20 days left; the teaser comes from the live concert (ecou-demo).
"""
from datetime import date

import psycopg
import pytest
from llm import LLMClient

from radar import proposals as pr
from tests.support.db import db_url  # noqa: F401  (fixture)
from tests.support.radar_data import seed_live_concert_and_teaser, seed_radar, seed_setlists

pytestmark = [pytest.mark.integration, pytest.mark.llm]

TODAY = date(2027, 2, 28)
SCARCITY = ("ultimele bilete", "sold out", "aproape plin")


@pytest.fixture(scope="module")
def ctx(db_url):
    with psycopg.connect(db_url, autocommit=True) as conn:
        ids = seed_radar(conn)
        seed_setlists(conn, ids)
        seed_live_concert_and_teaser(conn, ids)
        return pr.load_post_context(conn, ids["concerts"]["ecou-brasov"], TODAY)


def test_tc_tr_15_real_model_five_runs(ctx):
    assert (ctx.city, ctx.date_text, round(ctx.sold_pct, 2), ctx.teaser_render_id is not None) == \
        ("Brașov", "20 martie", 0.4, True)
    client = LLMClient.from_env()
    runs = [pr.propose_post(ctx, client) for _ in range(5)]
    report = []
    for run in runs:
        proposal = run.proposal
        errors = pr.check_post(ctx, proposal)  # the TC-TR-14 checks: schema, city, date, ≤ 150, numbers
        errors += [f"„{c}” la 40% vândut" for c in SCARCITY if c in proposal["caption"].lower()]
        if proposal["proposed_at"] != "2027-03-02T19:00:00+02:00":
            errors.append(f"momentul propus: {proposal['proposed_at']}")
        report.append((run.source, run.attempts, proposal["caption"], errors))
    passed = sum(not errors for *_, errors in report)
    from_model = sum(source == "llm" for source, *_ in report)
    summary = f"TC-TR-15: {passed} din 5 ({from_model} de la model, restul din șablon)"
    print(summary, *report, sep="\n")
    assert from_model, f"modelul nu a răspuns în nicio rulare; verifică LLM_API_KEY și LLM_TIMEOUT_SECONDS\n{report}"
    assert passed == 5, f"{summary}\n{report}"

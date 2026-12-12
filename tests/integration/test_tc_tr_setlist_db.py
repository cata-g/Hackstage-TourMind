"""#44 on the database: scores from `reactions`, planned setlist from `setlist` (D01 §1, D04 §1)."""
import copy

import psycopg
import pytest

from radar import setlist as sl
from tests.support.db import db_url  # noqa: F401  (fixture)
from tests.support.radar_data import seed_radar, seed_setlists
from tests.support.scripted_llm import ScriptedLLM

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def world(db_url):
    with psycopg.connect(db_url, autocommit=True) as conn:
        ids = seed_radar(conn)
        seed_setlists(conn, ids)
        return ids


def _breaks_the_encore(ctx):
    order = ctx.planned.copy()
    order[-2], order[-1] = order[-1], order[-2]
    return {"target_concert_id": ctx.target_concert_id, "data_basis": ctx.data_basis,
            "previous_setlist": ctx.planned, "setlist": order,
            "changes": [{"song": order[-2], "from": 14, "to": 13, "reason": "Acasă (0,90) mai devreme."},
                        {"song": order[-1], "from": 13, "to": 14, "reason": "Ultimul tren (0,64) la final."}]}


def test_tc_tr_12_encore_broken_twice_then_rules(db_url, world):
    with psycopg.connect(db_url) as conn:
        ctx = sl.load_context(conn, world["concerts"]["ecou-brasov"])
        assert ctx.data_basis == "1 concert (Cluj, date demonstrative)" and ctx.city == "Brașov"
        assert [s.ref for s in ctx.songs][-1] == "acasa" and ctx.songs[-1].is_encore
        assert ctx.by_ref()["liniste"].score == pytest.approx(0.29)
        llm = ScriptedLLM(_breaks_the_encore(ctx), _breaks_the_encore(ctx))
        result = sl.setlist_proposal(conn, world["concerts"]["ecou-brasov"], llm)
    assert (result.source, result.attempts) == ("rules", 2)
    assert "Regula 2" in llm.prompts[1]
    assert {(c["song"], c["from"], c["to"]) for c in result.proposal["changes"]} == {("ecou", 9, 7), ("liniste", 7, 9)}
    assert sl.check_proposal(ctx, result.proposal) == []


def test_tc_tr_18_no_played_concert_is_inactive(db_url, world):
    with psycopg.connect(db_url) as conn:  # not autocommit: rolled back on exit
        conn.execute("DELETE FROM reactions")
        result = sl.setlist_proposal(conn, world["concerts"]["ecou-brasov"], ScriptedLLM())
        conn.rollback()
    assert (result.status, result.message) == ("inactive", "Primul concert nu are încă date")


@pytest.mark.llm
def test_tc_tr_13_real_model_five_runs(db_url, world):
    llm_pkg = pytest.importorskip("llm", reason="the shared LLM client is #5")
    client = llm_pkg.LLMClient.from_env()
    with psycopg.connect(db_url) as conn:
        ctx = sl.load_context(conn, world["concerts"]["ecou-brasov"])
    passed = 0
    for _ in range(5):
        result = sl.propose_setlist(ctx, client)
        order = result.proposal["setlist"]
        ok = (sl.check_proposal(ctx, copy.deepcopy(result.proposal)) == []
              and abs(order.index("scrisoare") - order.index("liniste")) > 1
              and result.proposal["data_basis"] == "1 concert (Cluj, date demonstrative)")
        passed += ok
    assert passed == 5, f"{passed} din 5"

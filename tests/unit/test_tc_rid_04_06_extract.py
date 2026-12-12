"""#35 · the rider extraction without a database (21 §5.1, T21 §1).

TC-RID-04: the channel check (correct, channel 7 missing, channel 12 twice). TC-RID-06: normalization and merging.
Also the rule-based variant on the real test rider (what runs with no LLM), the scanned PDF and a broken file.
"""
import copy

import pytest
from llm import FakeLLM

from rider.extract import (NO_CHANNEL_TABLE, SCANNED, Table, _qty, attach_rows, channel_check, channel_numbers, compact_channels,
                           extract, input_list, merge, read_pdf, rule_requirements)
from rider.normalize import normalize
from tests.support.rider_data import RIDER_PDF, SCANNED_PDF, mismatches

RECORDED = FakeLLM.recorded("rid_extract_artistx").answers[0]


@pytest.fixture(scope="module")
def content():
    return read_pdf(RIDER_PDF.read_bytes())


def _reqs():
    return copy.deepcopy(RECORDED["requirements"])


def test_tc_rid_01_tables_keep_their_page(content):
    """The PDF side of TC-RID-01: the input list on page 3 and the backline on page 6."""
    pages = {t.page: t for t in content.tables}
    assert sorted(pages) == [3, 6]
    assert pages[3].rows[0] == ["Ch", "Source", "Mic / DI", "Notes"] and len(pages[3].rows) == 12
    assert pages[6].rows[0] == ["#", "Item", "Qty"] and len(pages[6].rows) == 12
    assert input_list(content.tables) is pages[3]
    assert content.pages == 6 and content.chars > 200


def test_tc_rid_04_all_channels(content):
    check = channel_check(_reqs(), input_list(content.tables))
    assert check["ok"] and check["message"] == "Am extras canalele 1–16 din tabelul de pe pagina 3"


def test_tc_rid_04_channel_7_missing(content):
    reqs = _reqs()
    next(r for r in reqs if r["channel"] == "6-7").update(channel="6", qty=1)
    check = channel_check(reqs, input_list(content.tables))
    assert not check["ok"] and check["channels"]["missing"] == [7]
    assert "lipsește canalul 7" in check["message"]


def test_tc_rid_04_channel_12_twice(content):
    reqs = _reqs() + [{"category": "mic", "item": "Shure SM58", "qty": 1, "channel": "12", "brought_by_band": False,
                       "source_page": 3}]
    check = channel_check(reqs, input_list(content.tables))
    assert not check["ok"] and check["channels"]["duplicated"] == [12]
    assert "canalul 12 apare de mai multe ori" in check["message"]


def test_rider_without_a_channel_table():
    """21 §10: the requirements come from the text, and the check says there is no channel table."""
    assert channel_check(_reqs(), None)["message"] == NO_CHANNEL_TABLE
    assert input_list([Table(6, [["#", "Item", "Qty"], ["1", "Drum throne", "1"]])]) is None


def test_tc_rid_06_normalization():
    assert [normalize(n) for n in ("Shure SM-58", "Active DI", "floor monitor", "DI activă", "Drum riser")] == \
        ["shuresm58", "diactiv", "wedge", "diactiv", "praticabil"]


def test_tc_rid_06_five_dis_and_the_spare_become_one():
    dis = [r for r in _reqs() if r["category"] == "di"]
    assert [r["channel"] for r in dis] == ["8", "9-10", "15-16", None]  # the spare one comes from the text
    (merged,) = merge(dis)
    assert (merged["item_normalized"], merged["qty"], merged["channel"]) == ("diactiv", 6, "8-10, 15-16")


def test_tc_rid_02_recorded_answer_merges_into_the_24_expected():
    assert mismatches(merge(_reqs())) == []


def test_channels_ranges_and_quantities():
    assert channel_numbers("8-10, 15–16") == [8, 9, 10, 15, 16]
    assert compact_channels([2, 4, 5, 11]) == "2, 4-5, 11"
    assert _qty("2–3") == (3, "interval 2–3")  # 21 §10: the maximum, the range noted


def test_rule_based_variant_finds_the_24_requirements(content):
    """With no LLM (or after a rejected answer) the rules still read the test rider completely."""
    items = merge(rule_requirements(content))
    assert mismatches(items) == []
    result = extract(RIDER_PDF.read_bytes(), None)
    assert result.status == "done" and result.extraction["source"] == "rules"
    assert result.extraction["message"] == "Am extras canalele 1–16 din tabelul de pe pagina 3"


def test_tc_rid_05_scanned_pdf_gives_no_requirements():
    llm = FakeLLM()
    result = extract(SCANNED_PDF.read_bytes(), llm)
    assert (result.status, result.error, result.items) == ("failed", SCANNED, [])
    assert result.extraction["message"] == \
        "Rider-ul pare scanat. Pentru moment funcționează doar PDF-uri generate din calculator."
    assert llm.calls == []  # nothing is sent to the model


def test_broken_file_is_not_a_crash():
    result = extract(b"%PDF-1.4 this is not really a pdf", None)
    assert (result.status, result.error, result.items) == ("failed", "invalid_pdf", [])


def test_model_answers_keep_their_input_list_rows(content):
    """The stage plot (#36) needs the source row: the merged DI keeps bass, keys and playback, KSM9 the lead vocal."""
    items = {i["item_normalized"]: i for i in merge(attach_rows(_reqs(), content))}
    assert all(word in items["diactiv"]["raw_text"] for word in ("Bass", "Keys L/R", "Playback L/R"))
    assert "Lead vocal" in items["shureksm9"]["raw_text"]

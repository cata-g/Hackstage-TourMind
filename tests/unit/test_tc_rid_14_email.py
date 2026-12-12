"""#37 · TC-RID-14: the email for Cluj with `FakeLLM` (a good answer, then one without the DI) (21 §5.4, T21 §3)."""
from datetime import date

from llm import FakeLLM

from rider.email import PROMPT_VERSION, TEMPLATE, EmailInput, missing_elements, subject, template, write

RED = [{"label": "Wedge", "qty": 5, "item_normalized": "wedge", "reason": "sala are 4, rider-ul cere 5",
        "venue_value": "4"},
       {"label": "32A CEE", "qty": 3, "item_normalized": "32acee",
        "reason": "sala are 2 circuite de 32 A, rider-ul cere 3 (stage left)", "venue_value": "2"}]
YELLOW = [{"label": "Shure KSM9", "qty": 1, "item_normalized": "shureksm9",
           "reason": "echivalent, de confirmat: sala are Shure Beta 58A (2)", "venue_value": "Shure Beta 58A × 2"},
          {"label": "Active DI", "qty": 6, "item_normalized": "diactiv",
           "reason": "sala are 4 din 6: lipsesc 2, se pot aduce de trupă", "venue_value": "4"}]


def cluj(**kw) -> EmailInput:
    return EmailInput(artist="Artist X", city="Cluj-Napoca", venue="Hala Someș", concert_date=date(2027, 2, 27),
                      language="ro", contact_name="Mihai P.", tour_manager="Ioana D.", has_sheet=True,
                      red=list(RED), yellow=list(YELLOW),
                      band=[{"label": "Shure SM81", "qty": 3, "item_normalized": "shuresm81", "reason": "adus de trupă",
                             "venue_value": None}], **kw)


def test_tc_rid_14_good_answer_is_kept():
    llm = FakeLLM.recorded("rid_email_cluj")
    email = write(cluj(), llm)
    assert email.source == "llm" and email.missing == []
    assert email.subject == "Artist X · Cluj-Napoca, 27.02.2027: confirmări tehnice"
    assert "20.02.2027" in email.body  # the concert minus 7 days
    assert missing_elements(email.body, cluj()) == []  # all 4 red and yellow elements
    assert email.body.startswith("Bună ziua")  # Romanian (venues.language = ro)
    (call,) = llm.calls
    assert call["prompt_version"] == PROMPT_VERSION and "română" in call["prompt"] and "20.02.2027" in call["prompt"]
    assert all(c["label"] in call["prompt"] for c in RED + YELLOW)


def test_tc_rid_14_answer_without_the_di_falls_back_to_the_template():
    good = FakeLLM.recorded("rid_email_cluj").answers[0]["body"]
    without_di = "\n".join(line for line in good.splitlines() if "DI" not in line)
    llm = FakeLLM({"body": without_di})
    email = write(cluj(), llm)
    assert email.source == TEMPLATE and len(llm.calls) == 1  # no retry: straight to the template (21 §5.4)
    assert email.missing == ["Active DI"]
    assert missing_elements(email.body, cluj()) == []
    for c in RED + YELLOW:
        assert f"{c['qty']} × {c['label']}" in email.body
    assert "20.02.2027" in email.body and "Shure SM81" in email.body


def test_without_a_model_the_template_is_used():
    email = write(cluj(), None)
    assert email.source == TEMPLATE and email.body == template(cluj())


def test_unavailable_model_gives_the_template():
    email = write(cluj(), FakeLLM.unavailable())
    assert email.source == TEMPLATE and missing_elements(email.body, cluj()) == []


def test_a_missing_deadline_is_caught():
    good = FakeLLM.recorded("rid_email_cluj").answers[0]["body"]
    assert missing_elements(good.replace("20.02.2027", "curând"), cluj()) == ["termenul 20.02.2027"]


def test_english_venue_gets_the_english_template():
    data = cluj(); data.language = "en"
    body = template(data)
    assert body.startswith("Hello Mihai P.") and "Please confirm by 20.02.2027." in body
    assert subject(data) == "Artist X · Cluj-Napoca, 27.02.2027: confirmări tehnice"


def test_venue_without_a_sheet_asks_for_it():
    data = cluj(); data.has_sheet = False
    assert "fișa tehnică a sălii" in template(data)

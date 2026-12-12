"""#43: sales pace, projection and break-even (23 §5, §6). Values from date-de-test/D01 §3.4."""
from datetime import date

import pytest

from app.radar import calc
from app.radar.sales_csv import CsvError, parse
from tests.support.radar_data import SALES_CURVE, ticket_sales_csv

TODAY = date(2027, 2, 28)


def _pace(sold, capacity, concert_date):
    return calc.compute_pace(sold, capacity, (concert_date - TODAY).days, SALES_CURVE)


def test_tc_tr_02_pace_and_projection():
    iasi = _pace(702, 900, date(2027, 3, 6))
    brasov = _pace(400, 1000, date(2027, 3, 20))
    timisoara = _pace(392, 800, date(2027, 3, 27))

    assert [p.days_before for p in (iasi, brasov, timisoara)] == [6, 20, 27]
    assert [float(p.expected_pct) for p in (iasi, brasov, timisoara)] == [0.82, 0.62, 0.45]
    assert [round(float(p.ratio), 3) for p in (iasi, brasov, timisoara)] == [0.951, 0.645, 1.089]
    assert [p.status for p in (iasi, brasov, timisoara)] == ["green", "red", "green"]
    assert [p.projected for p in (iasi, brasov, timisoara)] == [856, 645, 800]  # Timișoara capped at capacity
    assert iasi.as_dict()["ratio"] == 0.951 and iasi.as_dict()["sold_pct"] == 0.78


@pytest.mark.parametrize("ratio, status", [(0.95, "green"), (0.9499, "yellow"), (0.85, "yellow"), (0.8499, "red")])
def test_tc_tr_03_thresholds(ratio, status):
    assert calc.pace_status(ratio) == status


def test_tc_tr_03_sold_out_is_green_with_label():
    pace = calc.compute_pace(1200, 1200, 1, SALES_CURVE)  # ratio 1 / 0.97 alone would be green anyway
    low_curve = calc.compute_pace(800, 800, 10, [(10, 1.0)])
    assert pace.status == "green" and pace.sold_out and pace.as_dict()["label"] == "sold out"
    assert low_curve.sold_out and low_curve.status == "green"


def test_tc_tr_03_outside_the_curve_takes_the_nearest_end():
    assert calc.expected_share(SALES_CURVE, 75) == calc.expected_share(SALES_CURVE, 60)
    assert float(calc.expected_share(SALES_CURVE, 75)) == 0.15
    assert float(calc.expected_share(SALES_CURVE, -3)) == 1.0
    assert float(calc.expected_share(SALES_CURVE, 13)) == pytest.approx(0.715)  # D01 §3.4, 2027-03-07


def test_tc_tr_04_break_even():
    brasov = _pace(400, 1000, date(2027, 3, 20))
    iasi = _pace(702, 900, date(2027, 3, 6))

    assert calc.net_price(120, "0.10") == 108
    assert calc.break_even_tickets(75000, 120, "0.10") == 695
    assert calc.alert_level(brasov.projected, 695) == "red"
    assert calc.break_even_tickets(62000, 120, "0.10") == 575
    assert calc.alert_level(iasi.projected, 575) is None
    # a cost that makes the threshold 600: 645 < 1.15 × 600 = 690 → yellow
    assert calc.break_even_tickets(600 * 108, 120, "0.10") == 600
    assert calc.alert_level(645, 600) == "yellow"


def test_tc_tr_04_alert_text():
    block = calc.break_even_block(cost_total_ron=75000, ticket_price_ron=120, fees_pct="0.10",
                                  pace=_pace(400, 1000, date(2027, 3, 20)))
    assert block["break_even"] == 695 and block["net_price"] == 108.0
    assert block["break_even_alert"]["level"] == "red"
    assert block["break_even_alert"]["text"] == (
        "La ritmul actual vinzi aproximativ 645 de bilete. Ca să nu pierzi bani îți trebuie 695. "
        "Mai sunt 20 de zile. Estimare, nu consultanță financiară.")


def test_tc_tr_04_missing_cost_and_sold_out():
    missing = calc.break_even_block(cost_total_ron=None, ticket_price_ron=120, fees_pct="0.10",
                                    pace=_pace(392, 800, date(2027, 3, 27)))
    assert missing["break_even"] is None
    assert missing["cost_missing_message"] == "Adaugă costul total al concertului ca să vezi pragul"
    sold_out = calc.break_even_block(cost_total_ron=10**6, ticket_price_ron=120, fees_pct="0.10",
                                     pace=calc.compute_pace(800, 800, 27, SALES_CURVE))
    assert sold_out["break_even"] is not None and sold_out["break_even_alert"] is None


@pytest.mark.parametrize("n, text", [(1, "1 zi"), (6, "6 zile"), (19, "19 zile"), (20, "20 de zile"),
                                     (105, "105 zile"), (120, "120 de zile"), (100, "100 de zile")])
def test_romanian_numerals(n, text):
    assert calc.ro_count(n, "zi", "zile") == text


def test_tc_rol_06_strip_costs_is_recursive():
    data = {"concerts": [{"city": "Brașov", "cost_total_ron": 1, "fees_pct": 0.1, "net_price": 108,
                          "break_even": 695, "break_even_alert": {"text": "…"}, "pace": {"ratio": 0.645}}],
            "venue": {"rent_price_ron": 20000, "name": "Arena Tâmpa"}}
    assert calc.strip_costs(data) == {"concerts": [{"city": "Brașov", "pace": {"ratio": 0.645}}],
                                      "venue": {"name": "Arena Tâmpa"}}


def test_ticket_sales_csv_matches_the_zone_totals():
    rows = parse(ticket_sales_csv())
    totals: dict = {}
    for r in rows:
        totals[r.concert_code] = totals.get(r.concert_code, 0) + r.sold
    assert totals == {"ecou-cluj": 1200, "ecou-iasi": 702, "ecou-brasov": 400, "ecou-timisoara": 392}
    assert all(r.sold >= 0 for r in rows)


def test_csv_rejects_bad_rows_with_their_line_numbers():
    with pytest.raises(CsvError) as exc:
        parse("concert_code,date,zone_code,sold\necou-iasi,2027-02-30,A,3\necou-iasi,2027-02-01,A,x\n"
              "ecou-iasi,2027-02-02,A,-1\necou-iasi,2027-02-03,,4\necou-iasi,2027-02-03,,5\n")
    assert [e["line"] for e in exc.value.errors] == [2, 3, 4, 6]
    with pytest.raises(CsvError):
        parse("concert,date,zone,sold\n")
    assert parse("﻿concert_code,date,zone_code,sold\necou-iasi,2027-02-03,,4\n\n")[0].zone_code is None

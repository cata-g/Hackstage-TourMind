"""TC-SR-19 · SR-07 (all songs insufficient) and the pure parts of the report (20 §4, §6): ranking, peaks on the
D04 curve, and the fixed summary using only numbers from the JSON."""
import json
from pathlib import Path

from llm import check_numbers
from reports import aggregate as agg
from reports.template import NOT_ENOUGH, NO_MATERIAL, template_summary
from tests.support.radar_data import SONGS
from tests.support.report_data import CLUJ, cluj_timeline

EXAMPLE = Path(__file__).resolve().parents[2] / "contracts/json/examples/show_report.valid.json"


def _song(position, mean, insufficient=False, title=None):
    return agg.Song(f"s{position}", position, title or f"Piesa {position}", position * 300.0, position * 300 + 240.0,
                    mean, mean, position * 300 + 100.0, 5, 3 if not insufficient else 2, insufficient)


def _report(songs, **over) -> dict:
    top, weakest, consecutive = agg.ranking(songs)
    report = {"concert": {"id": "00000000-0000-4000-8000-000000000001", "city": "Iași", "venue": "Sala Copou",
                          "date": "2027-03-06", "data_label": "real"},
              "kpis": {"tickets_sold": 700, "capacity": 900, "participants": 12, "participants_pct": 1.7,
                       "clips": 20, "photos": 4, "synced_pct": 90.0, "coverage_pct": 41.2,
                       "mean_reaction": agg.mean_reaction(songs)},
              "songs": agg.song_rows(songs), "peaks": [], "moment_of_night": None,
              "top": top, "weakest": weakest, "weakest_consecutive": consecutive, "issues": []}
    report.update(over)
    return report


def test_tc_sr_19_all_songs_insufficient_no_top_no_weakest_and_the_summary_says_so():
    songs = [_song(p, m, insufficient=True) for p, m in ((1, 0.7), (2, 0.4), (3, 0.6))]
    report = _report(songs)
    assert (report["top"], report["weakest"], report["weakest_consecutive"]) == ([], [], False)
    assert report["kpis"]["mean_reaction"] is None
    text = template_summary(report)
    assert NOT_ENOUGH in text and "Cele mai bune" not in text and "Recomandare" not in text


def test_report_ranking_skips_insufficient_songs_and_spots_consecutive_weakest():
    songs = [_song(1, 0.8), _song(2, 0.2, insufficient=True), _song(3, 0.3), _song(4, 0.35), _song(5, 0.9),
             _song(6, 0.7)]
    top, weakest, consecutive = agg.ranking(songs)
    assert top == ["Piesa 5", "Piesa 1", "Piesa 6"] and weakest == ["Piesa 3", "Piesa 4"] and consecutive
    assert agg.mean_reaction(songs) == round((0.8 + 0.3 + 0.35 + 0.9 + 0.7) / 5, 2)


def test_report_peaks_and_coverage_on_the_d04_curve():
    titles = {ref: ref for ref, *_ in CLUJ}
    windows = [agg.Window(float(t), ref, reaction, n) for t, ref, reaction, n in cluj_timeline()]
    assert agg.coverage_pct(windows) == 79.9
    assert [(p["song"], p["t"]) for p in agg.find_peaks(windows, titles)] == [("ecou", 2710), ("acasa", 4680),
                                                                              ("foc", 2430)]


def test_report_template_uses_only_numbers_from_the_json():
    example = json.loads(EXAMPLE.read_text(encoding="utf-8"))  # the Cluj report of 20 §5, with all 14 songs
    titles = {ref: title for ref, title, _tempo in SONGS}
    example["songs"] = agg.song_rows([agg.Song(ref, pos, titles[ref], start, end, mean, peak, tp, clips, users, False)
                                      for pos, (ref, start, end, mean, peak, tp, users, clips) in enumerate(CLUJ, 1)])
    text = template_summary(example)
    assert check_numbers(text, example) == []
    assert "Hala Someș, Cluj-Napoca: 1.200 de bilete vândute din 1.200 de locuri." in text
    assert "refrenul piesei «Ecou», cu reacția 0,96" in text
    assert "Cele mai bune piese: Acasă (0,90), Ecou (0,88), Foc (0,81)." in text
    assert "separați în setlist piesele Liniște și Scrisoare" in text
    assert text.count("Recomandare") == 1 and len(text.split()) <= 120


def test_report_template_without_material():
    report = _report([_song(1, None, insufficient=True)])
    report["kpis"].update(participants=0, clips=0, photos=0, participants_pct=0.0)
    assert NO_MATERIAL in template_summary(report)

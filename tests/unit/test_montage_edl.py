"""build_edl (11 §4, §5.5): consecutive slots with the same frame become one shot; the EDL row validates against
edl.schema.json and carries model, prompt_version, fallback_used and the validation report (TC-TMM-13)."""
import pytest
from llm import FakeLLM, schema_errors

from tests.support.montage_inputs import CHORUS_START_T, ana_input, mini_input, pick, uid
from worker.montage.director import direct, load_schema
from worker.montage.edl import EdlContext, build_edl, slot_seconds

CONCERT, FAN = uid("concert"), uid("fan-ana")
TARGET = {"width": 1080, "height": 1920, "fps": 30, "min_duration_s": 30, "max_duration_s": 60}
AUDIO = {"source": "studio", "key": "reference/x/ecou.wav", "media_id": None, "start_s": 41.2, "duration_s": 38.7}


def context(inp, **extra):
    """Every media starts 100 s before the segment, so src_in is 100 s plus the slot's offset in the segment."""
    offsets = {c["media"]: CHORUS_START_T - 100.0 for cands in inp["candidates"].values() for c in cands}
    return EdlContext(concert_id=CONCERT, fan_id=FAN, target=TARGET, audio=AUDIO, concert_offset_s=offsets,
                      segment={"song_id": uid("ecou"), "start_s": CHORUS_START_T, "end_s": CHORUS_START_T + 38.7},
                      cards={"outro": {"lines": ["Ecou · Artist X", "Cluj · 27.02.2027"], "duration_s": 2.5}},
                      **extra)


def test_the_edl_of_a_personal_clip_validates_and_covers_every_slot_once():
    inp, people = ana_input()
    result = direct(inp, None, participants=people)
    record = build_edl(inp, result, context(inp))
    assert schema_errors(record.json, load_schema("edl")) == []
    slots = [s for shot in record.json["shots"] for s in shot["slots"]]
    assert slots == list(range(20))  # every slot in exactly one shot, in order
    total = sum(shot["duration_s"] for shot in record.json["shots"])
    assert total == pytest.approx(sum(slot_seconds(inp, s) for s in inp["slots"]), abs=0.01)
    assert (record.json["mode"], record.json["kind"], record.json["fan_id"]) == ("fan", "personal_clip", FAN)


def test_shots_are_back_to_back_on_the_output_clock():
    inp, people = ana_input()
    shots = build_edl(inp, direct(inp, None, participants=people), context(inp)).json["shots"]
    assert shots[0]["start_s"] == 0.0
    for a, b in zip(shots, shots[1:]):
        assert b["start_s"] == pytest.approx(a["start_s"] + a["duration_s"], abs=0.002)


def test_consecutive_slots_with_the_same_frame_merge_into_one_shot():
    cands = {s: [{"cand": "long", "media": "A"}, {"cand": f"b{s}", "media": f"B{s}"}] for s in range(5)}
    inp = mini_input(["chorus"] * 5, cands)
    for s in inp["slots"]:
        s["concert_t"] = [100.0 + s["slot"] * 2, 102.0 + s["slot"] * 2]
    answer = pick(inp, {0: ("long", "none"), 1: ("long", "none"), 2: ("long", "none"), 3: ("b3", "zoom_in"),
                        4: ("long", "none")})
    record = build_edl(inp, direct(inp, FakeLLM(answer)), EdlContext(
        concert_id=CONCERT, target=TARGET, audio=AUDIO, concert_offset_s={"A": 90.0, "B3": 90.0}))
    shots = record.json["shots"]
    assert [s["slots"] for s in shots] == [[0, 1, 2], [3], [4]]
    assert [s["duration_s"] for s in shots] == [6.0, 2.0, 2.0] and shots[0]["start_s"] == 0.0
    assert shots[0]["src_in_s"] == 10.0  # slot 0 starts at 100 s in the concert, the media at 90 s
    assert shots[1]["effect"] == "zoom_in"


def test_photos_have_no_cut_point_and_videos_do():
    inp, people = ana_input()
    shots = build_edl(inp, direct(inp, None, participants=people), context(inp)).json["shots"]
    for shot in shots:
        assert (shot["src_in_s"] is None) == (shot["kind"] == "photo")
        if shot["kind"] == "video":
            assert shot["src_in_s"] >= 100.0 and shot["effect"] == "none"


def test_the_row_records_how_it_was_made():
    inp, people = ana_input()
    from worker.montage.fallback import rule_based
    by_model = build_edl(inp, direct(inp, FakeLLM(rule_based(inp, participants=people)[0]), participants=people),
                         context(inp))
    assert (by_model.model, by_model.fallback_used, by_model.prompt_version) == ("FakeLLM", False, "director_v1")
    by_rules = build_edl(inp, direct(inp, FakeLLM.invalid(2), participants=people), context(inp))
    assert (by_rules.model, by_rules.fallback_used) == (None, True)
    assert by_rules.validation["ok"] is True and set(by_rules.validation) == {"ok", "blocking", "warnings", "skipped"}


def test_soundtrack_results_are_timed_by_the_beats_and_need_explicit_cut_points():
    cands = {s: [{"cand": f"v{s}", "media": f"M{s}"}] for s in range(3)}
    inp = mini_input(["verse"] * 3, cands, output="aftermovie", beats=8)
    inp["audio"] = {"kind": "soundtrack", "song": "Live 1", "bpm": 120}
    assert slot_seconds(inp, inp["slots"][0]) == 4.0  # 8 beats at 120 bpm
    result = direct(inp, None, participants={f"M{s}": f"p{s}" for s in range(3)})
    ctx = EdlContext(concert_id=CONCERT, target=TARGET, audio={**AUDIO, "source": "soundtrack"},
                     src_in_s={f"v{s}": 10.0 * s for s in range(3)})
    shots = build_edl(inp, result, ctx).json["shots"]
    assert [(s["duration_s"], s["src_in_s"]) for s in shots] == [(4.0, 0.0), (4.0, 10.0), (4.0, 20.0)]
    with pytest.raises(ValueError, match="no cut point"):
        build_edl(inp, result, EdlContext(concert_id=CONCERT, target=TARGET, audio=AUDIO))


def test_a_slot_that_cannot_be_timed_is_an_error():
    inp = mini_input(["verse"], {0: [{"cand": "a", "media": "A"}]})
    inp["audio"] = {"kind": "soundtrack", "song": "x"}  # no bpm and no concert_t
    with pytest.raises(ValueError, match="neither concert_t nor an audio bpm"):
        slot_seconds(inp, inp["slots"][0])


def test_a_cut_before_the_start_of_its_media_is_an_error():
    inp, people = ana_input()
    result = direct(inp, None, participants=people)
    late = EdlContext(concert_id=CONCERT, target=TARGET, audio=AUDIO,
                      concert_offset_s={c["media"]: CHORUS_START_T + 500 for cs in inp["candidates"].values() for c in cs})
    with pytest.raises(ValueError, match="before its media"):
        build_edl(inp, result, late)


def test_an_output_that_breaks_v1_cannot_become_an_edl():
    inp, people = ana_input()
    result = direct(inp, None, participants=people)
    result.output["assignments"].pop()
    with pytest.raises(ValueError, match="breaks V1"):
        build_edl(inp, result, context(inp))

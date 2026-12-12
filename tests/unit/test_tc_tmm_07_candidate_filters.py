"""TC-TMM-07 · TMM-04: the mandatory candidate filters (11 §6), on synthetic candidates."""
import pytest

from montage.candidates import gather_candidates, is_eligible, score, section_match
from montage.types import Slot
from tests.support.montage_data import START_T, clip, photo, reaction_bins

LIVE_SLOT = Slot(0, "chorus", 4, 60.0, 62.0, (START_T + 60.0, START_T + 62.0))
SOUND_SLOT = Slot(0, "chorus", 4, 60.0, 62.0, None)
BINS = reaction_bins()


def ids(g):
    return {c["media"] for cands in g.candidates.values() for c in cands}


def gather(media, *, slot=LIVE_SLOT, mode="fan", output="personal_clip", fan="ana", variant="default"):
    return gather_candidates(media, [slot], BINS, mode=mode, output=output, fan_id=fan, variant=variant)


def test_tc_tmm_07_each_excluded_case_and_the_one_that_gets_in():
    media = [
        clip("good", "ana", 50, 80),
        clip("hidden", "ana", 50, 80, hidden=True),
        clip("sync059", "ana", 50, 80, sync=0.59),
        clip("lowq", "ana", 50, 80, quality=0.34),
        photo("photo049", "ana", 61, sync=0.49),
        photo("pro_unplaced", None, 0, source="pro", status="unplaced"),
    ]
    assert ids(gather(media)) == {"good"}  # personal clip, live sound: only the good clip


def test_boundary_values_are_included():
    media = [clip("sync060", "ana", 50, 80, sync=0.6), clip("q035", "ana", 50, 80, quality=0.35),
             photo("photo050", "ana", 61, sync=0.5)]
    assert ids(gather(media)) == {"sync060", "q035", "photo050"}


@pytest.mark.parametrize("output,variant,mode,expected", [
    ("aftermovie", "default", "tour", True),   # the soundtrack aftermovie: the exact moment does not matter
    ("teaser", "long", "tour", True),           # long teaser, on the soundtrack
    ("carousel", "default", "tour", True),
    ("teaser", "default", "tour", False),       # default teaser is live multicam: needs a moment
    ("personal_clip", "default", "fan", False),  # a fan's clip never takes another person's photo
    ("reel", "default", "tour", False),
])
def test_tc_tmm_07_pro_unplaced_photo_only_where_the_moment_does_not_matter(output, variant, mode, expected):
    pro = photo("pro", None, 0, source="pro", status="unplaced")
    assert is_eligible(pro, mode=mode, output=output, fan_id="ana", variant=variant) is expected


def test_pro_unplaced_photo_reaches_the_soundtrack_slots_but_not_the_live_ones():
    pro = photo("pro", None, 0, source="pro", status="unplaced")
    assert ids(gather([pro], slot=SOUND_SLOT, mode="tour", output="aftermovie")) == {"pro"}
    assert ids(gather([pro], mode="tour", output="teaser")) == set()
    assert ids(gather([pro], slot=SOUND_SLOT, mode="tour", output="teaser", variant="long")) == {"pro"}


def test_the_aftermovie_takes_unplaced_media_live_sound_results_do_not():
    """Product decision (12.12): the aftermovie lays any clip or photo on its soundtrack, muted; placement on a song of
    the concert only feeds the statistics. Live-sound results still need it (picture and sound from the same moment)."""
    fan_photo = photo("fanphoto", "ana", 0, status="unplaced")
    unplaced_clip = clip("c", "ana", 50, 80)
    unplaced_clip = unplaced_clip.__class__(**{**unplaced_clip.__dict__, "status": "unplaced"})
    assert is_eligible(fan_photo, mode="tour", output="aftermovie")
    assert is_eligible(unplaced_clip, mode="tour", output="aftermovie")
    assert not is_eligible(unplaced_clip, mode="tour", output="teaser")
    assert not is_eligible(unplaced_clip, mode="fan", output="personal_clip", fan_id="ana")
    failed = unplaced_clip.__class__(**{**unplaced_clip.__dict__, "status": "failed"})
    no_consent = unplaced_clip.__class__(**{**unplaced_clip.__dict__, "consent_promo": False})
    assert not is_eligible(failed, mode="tour", output="aftermovie")
    assert not is_eligible(no_consent, mode="tour", output="aftermovie")  # consent still gates official results


def test_aftermovie_spreads_first_choices_over_every_clip():
    """Homogeneous aftermovie: with 3 equally good clips and 6 slots, each clip is a first choice twice, and a clip that
    comes back shows another stretch of itself."""
    slots = [Slot(i, "verse", 4, 2.0 * i, 2.0 * i + 2.0, None) for i in range(6)]
    media = [clip(name, "ana", 0, 40) for name in ("a", "b", "c")]
    got = gather_candidates(media, slots, BINS, mode="tour", output="aftermovie")
    firsts = [got.candidates[str(s.slot)][0]["media"] for s in slots]
    assert sorted(firsts) == ["a", "a", "b", "b", "c", "c"]
    starts = {}
    for s in slots:
        ref = got.refs[got.candidates[str(s.slot)][0]["cand"]]
        starts.setdefault(ref.media_id, []).append(ref.src_in_s)
    assert all(len(set(v)) == len(v) for v in starts.values())  # never the same stretch twice


def test_live_sound_needs_a_clip_that_covers_the_whole_slot():
    media = [clip("covers", "ana", 50, 80), clip("starts_late", "ana", 61, 90), clip("ends_early", "ana", 40, 61)]
    assert ids(gather(media)) == {"covers"}
    # on the soundtrack any stretch long enough will do
    assert ids(gather(media, slot=SOUND_SLOT, mode="tour", output="aftermovie")) == {"covers", "starts_late", "ends_early"}


def test_photos_in_the_personal_clip_are_the_fans_own_only():
    media = [photo("mine", "ana", 61), photo("theirs", "mihai", 61)]
    assert ids(gather(media)) == {"mine"}
    assert ids(gather(media, mode="tour", output="teaser", fan=None)) == {"mine", "theirs"}


def test_consent_tour_needs_it_fan_mode_waives_it_for_own_media_only():
    media = [clip("ana_no", "ana", 50, 80, consent=False), clip("mihai_no", "mihai", 50, 80, consent=False),
             clip("mihai_yes", "mihai", 50, 80, consent=True)]
    assert ids(gather(media)) == {"ana_no", "mihai_yes"}  # own without consent, others' only with it
    assert ids(gather(media, mode="tour", output="teaser", fan=None)) == {"mihai_yes"}
    assert ids(gather(media, fan="mihai")) == {"mihai_no", "mihai_yes"}


def test_top_five_per_slot_best_first_with_ids_only():
    media = [clip(f"m{i}", "ana" if i == 0 else "x", 50, 80, quality=0.5 + i * 0.04) for i in range(8)]
    g = gather(media)
    cands = g.candidates["0"]
    assert len(cands) == 5
    scores = [score(quality=c["quality"], reaction=c["reaction"], section="chorus", shot=c["shot"], source=c["source"],
                    own=c["own"]) for c in cands]
    assert scores == sorted(scores, reverse=True)
    assert cands[0]["own"] is True  # +0.15 for the fan's own media pushes m0 to the top despite lower quality
    assert all(set(c) <= {"cand", "media", "type", "own", "shot", "quality", "reaction", "source"} for c in cands)
    assert len({c["cand"] for c in cands}) == 5


def test_score_formula_table_and_bonuses():
    assert score(quality=0.8, reaction=0.9, section="chorus", shot="crowd_singing", source="fan", own=False) == \
        pytest.approx(0.5 * 0.8 + 0.3 * 0.9 + 0.2 * 1.0)
    assert score(quality=0.8, reaction=None, section="chorus", shot="stage_wide", source="pro", own=False) == \
        pytest.approx(0.5 * 0.8 + 0.0 + 0.2 * 0.6 + 0.10)  # pro on a stage shot: +0.10
    assert score(quality=0.5, reaction=0.5, section="verse", shot=None, source="fan", own=True) == \
        pytest.approx(0.25 + 0.15 + 0.2 * 0.5 + 0.15)  # no shot_type: 0.5 for every frame; own: +0.15
    assert [section_match("intro", s) for s in ("stage_wide", "crowd", "crowd_singing")] == [1.0, 0.8, 0.0]
    assert [section_match("bridge", s) for s in ("stage_close", "other", "crowd")] == [1.0, 0.8, 0.6]


def test_a_slot_nobody_covers_is_reported_not_emptied():
    g = gather([clip("far", "ana", 100, 130)])
    assert g.candidates == {} and g.uncovered == [0]

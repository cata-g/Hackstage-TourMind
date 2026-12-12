"""Segment selection (11 §5) and the slot grid (11 §5.5) on a synthetic 120 bpm song."""
import pytest

from montage import segment as seg
from montage.slots import build_slots
from montage.types import ReactionBin, Segment
from tests.support.montage_data import START_T, clip, make_song, reaction_bins

SONG = make_song()  # intro 0-16, verse 16-60, chorus 60-90, verse 90-120, chorus 120-150, bridge 150-175, outro 175-200
FLAT = reaction_bins(base=0.5)


def chorus_overlap(s: Segment, song=SONG) -> float:
    return sum(max(0.0, min(x.end, s.end_s) - max(x.start, s.start_s)) for x in song.sections if x.label == "chorus")


# --- personal clip (11 §5.1) -------------------------------------------------------------------------------------

def test_a_personal_segment_is_30_to_60_s_on_bar_boundaries_with_the_60_percent_rule():
    ana = [clip("a", "ana", 20, 110)]  # 90 s of her own frames
    s = seg.select_personal_segment(SONG, ana, FLAT)
    assert s.rule == "share" and s.own_coverage >= 0.6
    assert 30 <= s.duration_s <= 60
    assert s.start_s in SONG.downbeats  # cuts fall on bars
    assert s.end_s in SONG.downbeats or s.end_s in {x.end for x in SONG.sections}


def test_the_chorus_bonus_pulls_the_segment_onto_a_chorus():
    s = seg.select_personal_segment(SONG, [clip("a", "ana", 0, 200)], FLAT)  # flat reaction everywhere
    assert chorus_overlap(s) >= SONG.bar_s()  # nothing else separates the segments, so the +20% decides


def test_the_best_segment_follows_the_reaction_peak():
    bins = reaction_bins(base=0.2, peaks={130.0: 0.95, 140.0: 0.95})  # a hot spot in the second chorus
    s = seg.select_personal_segment(SONG, [clip("a", "ana", 0, 200)], bins)
    assert s.start_s < 135 < s.end_s


def test_frames_below_the_quality_floor_do_not_count_as_the_fans_own():
    assert seg.select_personal_segment(SONG, [clip("a", "ana", 20, 110, quality=0.3)], FLAT) is None
    assert seg.select_personal_segment(SONG, [clip("a", "ana", 20, 110, hidden=True)], FLAT) is None
    assert seg.select_personal_segment(SONG, [clip("a", "ana", 20, 110, sync=0.5)], FLAT) is None


def test_under_30_s_of_own_footage_extends_to_30_s_and_keeps_every_usable_frame():
    ana = [clip("a", "ana", 62, 80)]  # 18 s only
    s = seg.select_personal_segment(SONG, ana, FLAT)
    assert s.rule == "all_usable"
    assert s.duration_s >= 30
    assert s.start_s <= 62 and s.end_s >= 80  # every usable frame of the fan is inside
    assert s.start_s in SONG.downbeats and s.end_s in SONG.downbeats  # and the cuts stay on bars
    assert seg.own_share_min(s) == 0.0  # the 60% rule is replaced by "all usable frames go in"


def test_off_grid_frames_are_snapped_to_the_bars_when_extending():
    s = seg.select_personal_segment(SONG, [clip("a", "ana", 63.4, 71.4)], FLAT)  # starts between two downbeats
    assert s.rule == "all_usable" and s.start_s <= 63.4 and s.end_s >= 71.4
    assert s.start_s in SONG.downbeats and s.end_s in SONG.downbeats


def test_scattered_footage_falls_back_to_the_densest_segment():
    scattered = [clip("a", "ana", 20, 32), clip("b", "ana", 120, 132)]  # 24 s over a 112 s span
    s = seg.select_personal_segment(SONG, scattered, FLAT)
    assert s.rule == "best_effort" and s.own_coverage < 0.6
    assert seg.own_share_min(s) == int(s.own_coverage * 100) / 100


def test_one_song_only_and_the_one_meeting_the_rule_first():
    other = make_song("song-2", start_t=2000.0)
    media = [clip("a", "ana", 20, 110), clip("b", "ana", 62, 70, song_id="song-2", start_t=2000.0)]
    bins = reaction_bins(base=0.5) + reaction_bins(base=0.5, start_t=2000.0, song_id="song-2")
    song, s = seg.select_personal([SONG, other], media, bins)
    assert song.song_id == "song-1" and s.rule == "share"
    assert seg.select_personal([other], [clip("a", "ana", 20, 110)], bins) is None  # no clip on that song


def test_own_share_min_is_sixty_percent_for_a_normal_segment():
    assert seg.own_share_min(Segment("s", 0, 40, 1.0, 0.8, "share")) == 0.6


# --- teaser and aftermovie (11 §5.3, §5.4) -----------------------------------------------------------------------

def test_moment_of_the_night_is_the_highest_window_with_at_least_three_sources():
    bins = [ReactionBin(10.0, 0.99, 2, "s"), ReactionBin(20.0, 0.80, 3, "s"), ReactionBin(30.0, 0.90, 5, "s"),
            ReactionBin(40.0, None, 0, "s")]
    assert seg.moment_of_night(bins).t == 30.0  # the 0.99 window has only 2 sources
    assert seg.moment_of_night([ReactionBin(10.0, 0.9, 2, "s")]) is None


def test_the_teaser_segment_is_12_s_around_the_peak_on_a_bar():
    peak = ReactionBin(START_T + 130.0, 0.96, 6, "song-1")
    s = seg.teaser_segment(SONG, peak)
    assert s.duration_s == pytest.approx(12.0)
    assert s.start_s in SONG.downbeats and s.start_s <= 135 <= s.end_s


def test_the_aftermovie_is_cut_at_the_section_boundary_closest_to_180_s():
    s = seg.aftermovie_segment(SONG)  # section ends in 150-210 s: 150, 175, 200 -> 175 is closest to 180
    assert (s.start_s, s.end_s) == (0.0, 175.0)
    short = make_song("short", duration=120.0, sections=(("intro", 0, 40), ("verse", 40, 120)))
    assert seg.aftermovie_segment(short).end_s == 120.0  # a short song plays in full


# --- slot grid (11 §5.5) -----------------------------------------------------------------------------------------

def slots_for(lo, hi, *, live=True):
    return build_slots(SONG, Segment("song-1", lo, hi, 0.0), live=live)


def test_slots_are_cut_on_downbeats_and_cover_the_segment_without_gaps():
    slots = slots_for(56, 76)
    assert slots[0].start_s == 56 and slots[-1].end_s == 76
    assert all(a.end_s == b.start_s for a, b in zip(slots, slots[1:]))
    assert all(s.start_s in SONG.downbeats for s in slots)
    assert [s.slot for s in slots] == list(range(len(slots)))


def test_slot_length_follows_the_section_and_never_crosses_a_boundary():
    slots = slots_for(52, 68)
    verse = [s for s in slots if s.section == "verse"]
    chorus = [s for s in slots if s.section == "chorus"]
    assert verse and chorus
    assert all(s.duration_s == 4.0 and s.beats == 8 for s in verse[:-1] + [verse[-1]])  # verse: 2 bars
    assert all(s.duration_s == 2.0 and s.beats == 4 for s in chorus)  # chorus: 1 bar
    assert verse[-1].end_s == 60.0 and chorus[0].start_s == 60.0  # the cut lands exactly on the section change
    intro = slots_for(0, 16)
    assert all(s.duration_s == 8.0 for s in intro)  # intro: 4 bars


def test_live_slots_carry_the_concert_interval_soundtrack_slots_do_not():
    live, sound = slots_for(60, 66), slots_for(60, 66, live=False)
    assert live[0].concert_t == (START_T + 60.0, START_T + 62.0)
    assert sound[0].concert_t is None
    assert live[0].to_json() == {"slot": 0, "section": "chorus", "beats": 4,
                                 "concert_t": [START_T + 60.0, START_T + 62.0]}
    assert "concert_t" not in sound[0].to_json()


def test_a_segment_that_does_not_start_on_a_downbeat_still_gets_a_first_slot():
    slots = slots_for(61.0, 70.0)
    assert slots[0].start_s == 61.0 and slots[-1].end_s == 70.0

"""TMI-07 step 1, TMI-08, TMI-09: candidate songs, concert axis, photos by capture time (10 §8.1, §8.4, §8.5)."""
from datetime import datetime, timedelta, timezone

import pytest

from worker.memory.placement import (PerformedSong, candidate_songs, concert_offset, locate,
                                     place_by_capture_time, starts_from_order)

STAGE = datetime(2027, 2, 27, 19, 0, tzinfo=timezone.utc)  # 21:00 Bucharest
PERFORMED = [PerformedSong("a", 0, 215), PerformedSong("b", 275, 500), PerformedSong("c", 560, 800)]


def test_concert_offset_is_start_plus_offset_in_song():
    assert concert_offset(275, 41.2) == pytest.approx(316.2)


@pytest.mark.parametrize("estimate,expected", [
    (None, ["a", "b", "c"]),  # no capture time: the whole setlist
    (100, ["a", "b"]),        # ±300 s reaches the start of b
    (900, ["c"]),
    (5000, ["a", "b", "c"]),  # nothing in the window (wrong phone clock): fall back to all
])
def test_candidate_songs_window(estimate, expected):
    assert candidate_songs(PERFORMED, estimate) == expected


def test_photo_during_a_song_is_placed_on_it():
    p = place_by_capture_time(STAGE + timedelta(seconds=300), STAGE, PERFORMED)
    assert (p.song_id, p.offset_in_song_s, p.concert_t) == ("b", 25, 300)


def test_photo_between_songs_has_no_song():
    p = place_by_capture_time(STAGE + timedelta(seconds=240), STAGE, PERFORMED)
    assert p.song_id is None and p.concert_t == 240


@pytest.mark.parametrize("seconds", [-60, 801])
def test_photo_outside_concert_is_not_placed(seconds):
    assert place_by_capture_time(STAGE + timedelta(seconds=seconds), STAGE, PERFORMED) is None


def test_photo_without_capture_time_is_not_placed():
    assert place_by_capture_time(None, STAGE, PERFORMED) is None


def test_capture_time_in_another_timezone():
    captured = datetime(2027, 2, 27, 21, 5, tzinfo=timezone(timedelta(hours=2)))  # 21:05 local = 19:05 UTC
    assert locate((captured - STAGE).total_seconds(), PERFORMED).song_id == "b"


def test_starts_from_order_keeps_known_and_adds_gaps():
    out = starts_from_order([("a", 215), ("b", 225), ("c", 240)], known={"b": 300})
    assert [(s.song_id, s.start_t, s.end_t) for s in out] == [("a", 0, 215), ("b", 300, 525), ("c", 585, 825)]

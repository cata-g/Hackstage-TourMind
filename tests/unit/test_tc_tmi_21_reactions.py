"""TC-TMI-21 · TMI-11: reaction timeline math on synthetic windows (10 §10)."""
import numpy as np
import pytest

from worker.memory.reactions import (MediaWindow, PerformedSong, compute_reactions, compute_timeline,
                                     confidence)

SONG = PerformedSong("s1", 0.0, 100.0)  # 10 windows of 10 s


def clip(participant, t, volume, *, singing=None, media="m", video=True):
    return MediaWindow(media_id=f"{media}-{participant}", participant=participant, is_video=video,
                       concert_t0=t, crowd_volume=volume, singing=singing)


def ramp(n=10):
    """One participant, volume rising linearly 0..1 across the 10 windows."""
    return [clip("a", i * 10.0 + 1, i / (n - 1)) for i in range(n)]


def expected_normalised(values):
    lo, hi = np.percentile(values, [5, 95])
    return np.clip((np.array(values) - lo) / (hi - lo), 0, 1)


def smooth3(values):
    return [float(np.mean(values[max(0, i - 1): i + 2])) for i in range(len(values))]


def test_tc_tmi_21_normalisation_weights_without_singing_and_smoothing():
    rows = compute_timeline(ramp(), [SONG])
    volume = expected_normalised([i / 9 for i in range(10)])
    # a single participant everywhere: density is flat and carries no contrast -> 0.5; singing is missing
    raw = [(0.4 * v + 0.2 * 0.5) / (0.4 + 0.2) for v in volume]  # weights renormalised without singing and motion
    expected = smooth3(raw)
    assert [r.reaction for r in rows] == pytest.approx(expected, abs=1e-6)
    # p5 / p95 clamping: the first and last windows sit outside [p5, p95]
    assert (rows[0].volume, rows[-1].volume) == (0.0, 1.0)
    assert all(r.singing is None and r.motion is None for r in rows)
    # no min-max stretch after smoothing: the strongest window stays below 1
    assert max(r.reaction for r in rows) < 1.0


def test_tc_tmi_21_singing_joins_with_its_weight():
    windows = [clip("a", i * 10.0 + 1, i / 9, singing=(9 - i) / 9) for i in range(10)]
    rows = compute_timeline(windows, [SONG])
    volume = expected_normalised([i / 9 for i in range(10)])
    singing = expected_normalised([(9 - i) / 9 for i in range(10)])
    raw = [(0.4 * v + 0.3 * s + 0.2 * 0.5) / 0.9 for v, s in zip(volume, singing)]
    assert [r.reaction for r in rows] == pytest.approx(smooth3(raw), abs=1e-6)


def test_tc_tmi_21_window_without_clips_is_null_with_confidence_none():
    windows = [w for w in ramp() if w.concert_t0 // 10 != 4]  # nobody filmed 40-50 s
    rows = compute_timeline(windows, [SONG])
    assert len(rows) == 10  # one row per 10 s over the whole concert
    gap = rows[4]
    assert (gap.reaction, gap.confidence, gap.n_sources) == (None, "none", 0)
    assert rows[3].reaction is not None and rows[5].reaction is not None  # the gap does not leak into neighbours
    assert [r.t for r in rows] == [i * 10.0 for i in range(10)]


def test_photos_and_soundless_clips_count_for_density_but_not_for_sources():
    windows = ramp() + [clip("b", 41, None, media="photo", video=False), clip("c", 42, None, media="mute")]
    rows = compute_timeline(windows, [SONG])
    assert rows[4].n_sources == 1  # only participant "a" has a clip with sound there
    only_extras = compute_timeline([clip("b", 41, None, media="photo", video=False)], [SONG])
    assert (only_extras[4].reaction, only_extras[4].confidence) == (None, "none")  # no sound, no reaction


@pytest.mark.parametrize("n,expected", [(0, "none"), (1, "low"), (2, "low"), (3, "medium"), (4, "medium"),
                                        (5, "high"), (12, "high")])
def test_confidence_bands(n, expected):
    assert confidence(n) == expected


def test_n_sources_counts_distinct_participants_with_sound():
    windows = [clip(p, 41, 0.5, media=f"m{k}") for k, p in enumerate("abcde")] + [clip("a", 43, 0.6, media="again")]
    row = compute_timeline(windows, [SONG])[4]
    assert (row.n_sources, row.confidence) == (5, "high")


def test_reactions_per_song_weighted_mean_peak_and_insufficient():
    performed = [PerformedSong("s1", 0.0, 50.0), PerformedSong("s2", 60.0, 100.0)]
    windows = []
    for i, p in enumerate("abcd"):  # 4 participants on song 1, rising towards a chorus at 30-40 s
        for t in range(0, 50, 10):
            windows.append(clip(p, t + 1, 0.2 + 0.15 * (t // 10), media=f"s1-{i}-{t}"))
    windows += [clip("a", 61, 0.3, media="s2a"), clip("b", 71, 0.4, media="s2b")]  # 2 participants on song 2
    timeline = compute_timeline(windows, performed)
    by_song = {r.song_id: r for r in compute_reactions(timeline, windows, performed)}

    s1, s2 = by_song["s1"], by_song["s2"]
    assert (s1.n_users, s1.insufficient) == (4, False)
    assert s1.n_clips == 20  # 4 participants x 5 windows, each its own clip
    assert s1.t_peak == 40.0  # volume rises monotonically, so the last window of the song is the peak
    assert s1.peak == max(r.reaction for r in timeline if r.song_id == "s1" and r.reaction is not None)
    in_song = [r for r in timeline if r.song_id == "s1" and r.n_sources >= 1]
    assert s1.mean == pytest.approx(sum(r.reaction * r.n_sources for r in in_song) / sum(r.n_sources for r in in_song))
    assert (s2.n_users, s2.insufficient) == (2, True)
    assert set(by_song) == {"s1", "s2"}  # a row for every performed song


def test_song_without_any_material_still_gets_a_row():
    performed = [PerformedSong("s1", 0.0, 50.0), PerformedSong("s2", 60.0, 100.0)]
    windows = [clip("a", 5, 0.5), clip("b", 15, 0.6), clip("c", 25, 0.4)]
    row = {r.song_id: r for r in compute_reactions(compute_timeline(windows, performed), windows, performed)}["s2"]
    assert (row.mean, row.peak, row.t_peak, row.n_clips, row.n_users, row.insufficient) == (None, None, None, 0, 0, True)


def test_empty_concert_has_no_timeline():
    assert compute_timeline([], []) == []

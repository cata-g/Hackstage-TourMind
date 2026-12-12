"""TMI-07 on synthetic audio: offset error ≤ 0.25 s (TC-TMI-13 threshold), unrelated audio stays below 0.3 (TC-TMI-14).

The real-footage versions of these checks (TC-TMI-13, TC-TMI-14) run once testdata/footage exists (#12).
"""
import numpy as np
import pytest

from tests.support.audio import SR, make_clip, make_song
from worker.memory.sync import (PLACE_MIN_CONFIDENCE, best_song, features, has_audio, sync_to_song)

MONTAGE_MIN_CONFIDENCE = 0.6  # 11 §6


@pytest.fixture(scope="module")
def songs():
    raw = {f"song-{i}": make_song(seed=i) for i in range(3)}
    return raw, {k: features(v) for k, v in raw.items()}


@pytest.mark.parametrize("start_s,duration_s", [
    (0.0, 20.0),     # from the first beat
    (37.3, 15.0),    # mid-song, off the beat grid
    (61.9, 10.0),    # short clip
    (80.0, 12.5),    # runs 2.5 s past the end: 80% overlap, still accepted
    (-3.0, 15.0),    # starts 3 s before the song: 80% overlap
])
def test_offset_within_quarter_second(songs, start_s, duration_s):
    raw, feats = songs
    clip = features(make_clip(raw["song-1"], start_s, duration_s, seed=7))
    result = sync_to_song(clip, feats["song-1"])
    assert abs(result.offset_in_song_s - start_s) <= 0.25
    assert result.confidence >= MONTAGE_MIN_CONFIDENCE


def test_picks_the_right_song_among_candidates(songs):
    raw, feats = songs
    clip = features(make_clip(raw["song-2"], 44.0, 15.0, seed=3))
    song_id, result = best_song(clip, feats)
    assert song_id == "song-2"
    assert abs(result.offset_in_song_s - 44.0) <= 0.25


def test_unrelated_audio_is_not_placed(songs):
    _, feats = songs
    other = make_song(seed=99)
    clip = features(make_clip(other, 20.0, 15.0, seed=5))
    _, result = best_song(clip, feats)
    assert result.confidence < PLACE_MIN_CONFIDENCE


def test_loud_crowd_still_syncs(songs):
    raw, feats = songs
    clip = features(make_clip(raw["song-0"], 25.0, 20.0, seed=11, crowd_snr_db=0.0))
    result = sync_to_song(clip, feats["song-0"])
    assert abs(result.offset_in_song_s - 25.0) <= 0.25


def test_clip_shorter_than_overlap_rule_returns_none(songs):
    raw, _ = songs
    long_clip = features(make_clip(raw["song-0"], 0.0, 30.0))
    tiny_song = features(raw["song-0"][: int(10 * SR)])
    assert sync_to_song(long_clip, tiny_song) is None


def test_silence_has_no_audio():
    assert not has_audio(np.zeros(SR, dtype=np.float32))
    assert has_audio(make_song(seed=1, duration_s=2.0))


def test_features_roundtrip(tmp_path, songs):
    _, feats = songs
    f = feats["song-0"]
    f.save(tmp_path / "f.npz")
    g = type(f).load(tmp_path / "f.npz")
    assert np.array_equal(f.chroma, g.chroma) and np.array_equal(f.onset, g.onset)

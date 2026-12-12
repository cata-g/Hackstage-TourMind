"""TC-TMM-15, TC-TMM-16 (audio part) · TMM-08: audio plan and -14 LUFS / -1 dBTP normalisation (11 §9)."""
import numpy as np
import pytest
import soundfile as sf

from tests.support.audio import SR, make_song
from worker.montage.audio import (AudioPlan, ClipInfo, count_clipped_peaks, measure_loudness, normalise_audio,
                                  plan_audio)

SONG = "reference/tour/songs/ecou.wav"


def clip(media, confidence, *, method="audio_song", covers=True, key="derived/x/audio.wav", clipped=0):
    return ClipInfo(media_id=media, sync_method=method, sync_confidence=confidence, covers_segment=covers,
                    audio_key=f"{key}-{media}", clipped_peaks=clipped)


def live(clips):
    return plan_audio(mode="live", clips=clips, song_key=SONG, song_start_s=41.2, duration_s=45.0)


def test_tc_tmm_15_all_clips_synced_by_sound_use_the_studio_song():
    plan = live([clip("a", 0.91), clip("b", 0.80), clip("c", 0.97)])
    assert (plan.source, plan.key, plan.start_s, plan.duration_s, plan.media_id) == ("studio", SONG, 41.2, 45.0, None)


def test_tc_tmm_15_one_clip_below_0_8_switches_to_the_best_fan_audio():
    plan = live([clip("a", 0.91), clip("b", 0.70), clip("c", 0.97)])
    assert plan.source == "fan_clip"
    assert plan.media_id == "c" and plan.key.endswith("-c") and plan.start_s == 0.0  # the most confident covering clip


def test_fan_audio_ties_go_to_the_clip_with_fewer_clipped_peaks():
    plan = live([clip("a", 0.75, clipped=120), clip("b", 0.75, clipped=3), clip("c", 0.75, clipped=None)])
    assert plan.media_id == "b"


def test_fan_audio_needs_one_clip_that_covers_the_whole_segment():
    assert live([clip("a", 0.7, covers=False), clip("b", 0.7, covers=False)]) is None
    soundless = ClipInfo("a", "exif", 0.9, covers_segment=True, audio_key=None)  # covers it, but has no sound
    assert live([soundless, clip("b", 0.7, covers=False)]) is None
    assert live([]) is None


def test_soundtrack_mode_keeps_the_song_with_one_second_fades():
    plan = plan_audio(mode="soundtrack", clips=[clip("a", 0.2)], song_key=SONG, song_start_s=0.0, duration_s=180.0)
    assert (plan.source, plan.fade_in_s, plan.fade_out_s) == ("soundtrack", 1.0, 1.0)
    assert plan.to_edl()["fade_out_s"] == 1.0


def test_clipped_peaks_are_counted():
    y = np.zeros(1000, dtype=np.float32)
    y[[10, 20, 30]] = 1.0
    y[40] = -0.995
    assert count_clipped_peaks(y) == 4


@pytest.mark.parametrize("gain", [0.03, 0.4, 1.0], ids=["very-quiet", "normal", "full-scale"])
def test_tc_tmm_16_normalised_audio_is_minus_14_lufs_with_headroom(tmp_path, gain):
    src = tmp_path / "src.wav"
    sf.write(src, make_song(seed=3, duration_s=40.0) * gain, SR)
    plan = AudioPlan("studio", "k", None, 5.0, 20.0)
    out = normalise_audio(src, tmp_path / "norm.wav", plan)
    lufs, peak = measure_loudness(out)
    assert lufs == pytest.approx(-14.0, abs=1.0)
    assert peak <= -1.0
    assert sf.info(out).duration == pytest.approx(20.0, abs=0.05)  # the planned segment, starting at 0


def test_soundtrack_fades_in_and_out(tmp_path):
    src = tmp_path / "src.wav"
    sf.write(src, make_song(seed=4, duration_s=30.0), SR)
    plan = plan_audio(mode="soundtrack", clips=[], song_key=SONG, song_start_s=0.0, duration_s=20.0)
    y, sr = sf.read(normalise_audio(src, tmp_path / "n.wav", plan))
    mono = np.abs(y).mean(axis=1) if y.ndim == 2 else np.abs(y)
    head, mid, tail = mono[: sr // 10].mean(), mono[10 * sr: 10 * sr + sr // 10].mean(), mono[-sr // 10:].mean()
    assert head < mid / 3 and tail < mid / 3  # silent at both ends, full level in the middle

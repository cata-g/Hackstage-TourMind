"""TC-TMI-19/20 · TMI-10: P0 signals on synthetic frames, clips and audio (10 §9)."""
import cv2
import numpy as np
import pytest

from tests.support.audio import SR, make_song
from worker.memory import signals as sg


def textured(seed=0, size=(360, 640)) -> np.ndarray:
    rng = np.random.default_rng(seed)
    img = cv2.GaussianBlur(rng.integers(0, 255, size, dtype=np.uint8), (0, 0), 1.2)
    return cv2.normalize(img, None, 40, 215, cv2.NORM_MINMAX)


def write_clip(path, frames, fps=30):
    h, w = frames[0].shape
    out = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), fps, (w, h))
    for f in frames:
        out.write(cv2.cvtColor(f, cv2.COLOR_GRAY2BGR))
    out.release()


def stable_frames(n, base):
    rng = np.random.default_rng(1)
    return [np.clip(base.astype(int) + rng.integers(-2, 3, base.shape), 0, 255).astype(np.uint8) for _ in range(n)]


def shaky_frames(n, base, amp=14):
    rng = np.random.default_rng(2)
    return [np.roll(base, (int(rng.integers(-amp, amp + 1)), int(rng.integers(-amp, amp + 1))), axis=(0, 1))
            for _ in range(n)]


def test_tc_tmi_20_blur_is_higher_on_the_blurred_frame():
    sharp = textured()
    soft = cv2.GaussianBlur(sharp, (0, 0), 4)
    assert sg.blur_var(soft) < sg.blur_var(sharp) / 5
    scores = sg.normalize_concert([
        sg.RawWindow(0, 2, sg.blur_var(f), None, 0.8, None) for f in (sharp, sharp, soft, soft)])
    assert scores[2].blur > scores[0].blur + 0.5


def test_tc_tmi_20_shake_is_higher_on_the_shaky_clip():
    base = textured()
    steady = sg.global_motion(stable_frames(10, base))
    shaky = sg.global_motion(shaky_frames(10, base))
    assert steady < 0.002 and shaky > 5 * steady


def test_exposure_penalises_dark_and_burnt_frames():
    good = textured()
    dark, burnt = (good // 8), np.full_like(good, 255)
    assert sg.exposure_score(good) > 0.8
    assert sg.exposure_score(dark) < 0.4 and sg.exposure_score(burnt) < 0.1


def test_quality_formula():
    assert sg.quality(0.2, 0.1, 0.9) == pytest.approx(0.5 * 0.8 + 0.3 * 0.9 + 0.2 * 0.9)
    assert sg.quality(0.2, None, 0.9) == pytest.approx(0.5 * 0.8 + 0.3 + 0.2 * 0.9)  # a photo has no shake


def test_tc_tmi_19_windows_every_2s_scores_in_range_and_quality_formula(tmp_path):
    base = textured()
    frames = stable_frames(150, base) + shaky_frames(75, base)  # 5 s stable, then 2.5 s shaking
    clip = tmp_path / "clip.avi"
    write_clip(clip, frames)
    audio = make_song(seed=3, duration_s=8.0)
    raw = sg.analyze_video(clip, 7.5, audio=audio, ref=audio, ref_offset_s=0.0)
    assert [(w.t0, w.t1) for w in raw] == [(0.0, 2.0), (2.0, 4.0), (4.0, 6.0), (6.0, 7.5)]
    scores = sg.normalize_concert(raw)
    for s in scores:
        for v in (s.blur, s.shake, s.exposure, s.quality, s.crowd_volume):
            assert v is not None and 0.0 <= v <= 1.0
        assert s.quality == pytest.approx(0.5 * (1 - s.blur) + 0.3 * (1 - s.shake) + 0.2 * s.exposure, abs=1e-3)
    assert scores[3].shake > scores[0].shake  # the shaking half is rated shakier


def test_crowd_volume_relative_to_reference_and_clip():
    song = make_song(seed=5, duration_s=10.0)
    quiet = song * 0.2
    loud_part = quiet.copy()
    loud_part[int(4 * SR):int(6 * SR)] *= 6  # the crowd roars over the song for 2 s
    # reference at the same offset: dB above the song, relative to the clip's median
    base = textured()
    frames = stable_frames(300, base)
    p = None
    import tempfile, pathlib
    with tempfile.TemporaryDirectory() as d:
        p = pathlib.Path(d) / "c.avi"
        write_clip(p, frames)
        raw = sg.analyze_video(p, 10.0, audio=loud_part, ref=song, ref_offset_s=0.0)
    rel = [w.crowd_rel for w in raw]
    assert rel[2] > max(rel[0], rel[1], rel[3], rel[4]) + 10  # the 4-6 s window stands out by ~15 dB


def test_normalisation_uses_concert_percentiles_and_never_leaves_0_1():
    windows = [sg.RawWindow(0, 2, v, 0.0, 0.8, c) for v, c in zip(np.linspace(5, 900, 40), np.linspace(-6, 12, 40))]
    scores = sg.normalize_concert(windows)
    assert all(0 <= s.blur <= 1 and 0 <= s.crowd_volume <= 1 for s in scores)
    assert scores[0].crowd_volume == 0.0 and scores[-1].crowd_volume == 1.0  # below p5 / above p95 are clamped
    assert scores[0].blur > scores[-1].blur  # sharper = less blur


def test_few_windows_fall_back_to_absolute_scales():
    one = sg.normalize_concert([sg.RawWindow(0, 2, 300.0, 0.001, 0.9, 1.0)])[0]
    assert 0 <= one.blur <= 1 and one.shake is not None and 0 <= one.shake <= 1 and one.crowd_volume == 0.5


def test_photo_window_is_a_single_row(tmp_path):
    from PIL import Image
    Image.fromarray(textured()).save(tmp_path / "p.jpg")
    (w,) = sg.analyze_photo(tmp_path / "p.jpg")
    assert (w.t0, w.t1, w.shake, w.crowd_rel) == (0.0, 0.0, None, None)
    assert sg.normalize_concert([w])[0].shake is None

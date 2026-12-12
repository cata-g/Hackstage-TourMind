"""Synthetic songs and phone-like clips for sync tests (no copyrighted audio needed)."""
import numpy as np

SR = 22050


def make_song(seed: int, duration_s: float = 90.0, bpm: float = 124.0) -> np.ndarray:
    """A chord per beat (random triads with harmonics) plus accented percussion: distinct harmony and rhythm."""
    rng = np.random.default_rng(seed)
    n = int(duration_s * SR)
    y = np.zeros(n)
    beat = 60.0 / bpm
    t_beat = np.arange(int(beat * SR)) / SR
    env = np.exp(-3 * t_beat)
    for k in range(int(duration_s / beat)):
        start = int(k * beat * SR)
        seg = slice(start, min(n, start + t_beat.size))
        m = seg.stop - seg.start
        root = 48 + rng.integers(0, 12)
        tone = np.zeros(m)
        for midi in (root, root + 4 + int(rng.integers(0, 2)) * -1, root + 7):
            f = 440.0 * 2 ** ((midi - 69) / 12)
            for h, a in ((1, 1.0), (2, 0.5), (3, 0.25)):
                tone += a * np.sin(2 * np.pi * f * h * t_beat[:m])
        y[seg] += 0.15 * tone * env[:m]
        click = int(0.03 * SR)
        y[start:start + click] += rng.uniform(0.2, 1.0) * rng.standard_normal(min(click, n - start)) * 0.3
    return (y / np.abs(y).max()).astype(np.float32)


def make_clip(song: np.ndarray, start_s: float, duration_s: float, seed: int = 0,
              gain: float = 0.4, crowd_snr_db: float = 6.0) -> np.ndarray:
    """A phone recording: a slice of the song (zero-padded past its edges), quieter, with crowd noise on top."""
    rng = np.random.default_rng(seed)
    n = int(duration_s * SR)
    start = int(round(start_s * SR))
    clip = np.zeros(n, dtype=np.float32)
    lo, hi = max(0, start), min(song.size, start + n)
    if hi > lo:
        clip[lo - start:hi - start] = song[lo:hi]
    clip *= gain
    signal_power = float(np.mean(clip ** 2)) or 1e-6
    noise = rng.standard_normal(n).astype(np.float32)
    noise *= np.sqrt(signal_power / 10 ** (crowd_snr_db / 10) / np.mean(noise ** 2))
    return clip + noise

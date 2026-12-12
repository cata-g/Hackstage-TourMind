"""P0 signals on 2 s windows (10 §9, TMI-10): blur, shake, exposure, quality, crowd_volume.

Pure functions on frames and audio. Raw values (Laplacian variance, motion, dB) are kept in `media.meta["signals"]`
and normalised on the whole concert's percentiles by `normalize_concert` (10 §9: "normalizat pe percentilele concertului"),
so the stored scores stay comparable as more media arrive.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

import cv2
import numpy as np
from PIL import Image

from worker.memory.features import SR

WINDOW_S = 2.0
SIGNAL_FPS = 5  # shake is measured at 5 fps (10 §9)
FRAMES_PER_BLUR = 3  # Laplacian variance averaged over 3 frames
MAX_SIDE = 480  # frames are analysed downscaled
EXPOSURE_TARGET = 0.45
CLIPPED_LOW, CLIPPED_HIGH = 0.02, 0.98
MIN_SPREAD = 1e-6
# absolute fallbacks when the concert has too few windows for percentiles (one clip, identical frames)
BLUR_REF_LOG = float(np.log1p(500.0))
SHAKE_REF = 0.02  # median shift, as a share of the frame diagonal per frame step at 5 fps


@dataclass(frozen=True)
class RawWindow:
    t0: float
    t1: float
    blur_var: float  # Laplacian variance (high = sharp)
    shake: float | None  # median global motion between frames, share of the diagonal (None for photos)
    exposure: float  # 0..1, 1 = well exposed
    crowd_rel: float | None  # dB over the reference, relative to the clip's median (None without audio)

    def to_json(self) -> dict:
        return {k: (None if v is None else round(float(v), 6)) for k, v in asdict(self).items()}


def _gray(frame: np.ndarray) -> np.ndarray:
    g = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY) if frame.ndim == 3 else frame
    h, w = g.shape
    scale = MAX_SIDE / max(h, w)
    if scale < 1:
        g = cv2.resize(g, (max(1, round(w * scale)), max(1, round(h * scale))), interpolation=cv2.INTER_AREA)
    return g


def blur_var(gray: np.ndarray) -> float:
    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


def exposure_score(gray: np.ndarray) -> float:
    """1 = mean brightness at 0.45 and no burnt or black areas."""
    g = gray.astype(np.float32) / 255.0
    mean_off = abs(float(g.mean()) - EXPOSURE_TARGET) / EXPOSURE_TARGET
    clipped = float(np.mean((g < CLIPPED_LOW) | (g > CLIPPED_HIGH)))
    return float(np.clip(1.0 - mean_off - clipped, 0.0, 1.0))


def global_motion(grays: list[np.ndarray]) -> float | None:
    """Median shift between consecutive frames (phase correlation), as a share of the diagonal."""
    if len(grays) < 2:
        return None
    h, w = grays[0].shape
    diag = float(np.hypot(h, w))
    window = cv2.createHanningWindow((w, h), cv2.CV_32F)
    shifts = []
    for a, b in zip(grays, grays[1:]):
        (dx, dy), _ = cv2.phaseCorrelate(a.astype(np.float32), b.astype(np.float32), window)
        shifts.append(np.hypot(dx, dy) / diag)
    return float(np.median(shifts))


def rms_db(y: np.ndarray) -> float:
    return float(20 * np.log10(np.sqrt(np.mean(np.square(y, dtype=np.float64))) + 1e-9))


def window_frames(proxy_path, duration_s: float) -> list[list[np.ndarray]]:
    """Gray frames of each 2 s window at ~5 fps, read in one sequential pass over the proxy."""
    cap = cv2.VideoCapture(str(proxy_path))
    try:
        fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
        step = max(1, round(fps / SIGNAL_FPS))
        n_windows = max(1, int(np.ceil(duration_s / WINDOW_S)))
        out: list[list[np.ndarray]] = [[] for _ in range(n_windows)]
        i = 0
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            if i % step == 0:
                w = min(n_windows - 1, int(i / fps // WINDOW_S))
                out[w].append(_gray(frame))
            i += 1
        return out
    finally:
        cap.release()


def analyze_video(proxy_path, duration_s: float, audio: np.ndarray | None = None,
                  ref: np.ndarray | None = None, ref_offset_s: float | None = None) -> list[RawWindow]:
    """Raw signals for each 2 s window. `ref` is the reference song (22.05 kHz) and `ref_offset_s` where the clip
    starts in it; without them (between songs) only the clip's own energy is used (10 §9)."""
    per_window = window_frames(proxy_path, duration_s)
    raws: list[tuple[float, float, float, float | None, float | None]] = []
    for w, grays in enumerate(per_window):
        t0, t1 = w * WINDOW_S, min((w + 1) * WINDOW_S, duration_s)
        if not grays or t1 <= t0:
            continue
        blur = float(np.mean([blur_var(g) for g in grays[:FRAMES_PER_BLUR]]))
        exposure = float(np.mean([exposure_score(g) for g in grays]))
        crowd_db = None
        if audio is not None:
            seg = audio[int(t0 * SR): int(t1 * SR)]
            if seg.size:
                crowd_db = rms_db(seg)
                if ref is not None and ref_offset_s is not None:
                    r0 = int((ref_offset_s + t0) * SR)
                    rseg = ref[max(0, r0): max(0, r0) + seg.size]
                    if rseg.size and r0 >= 0:
                        crowd_db -= rms_db(rseg)
        raws.append((t0, t1, blur, exposure, crowd_db, global_motion(grays)))
    if not raws:
        return []
    median_crowd = float(np.median([r[4] for r in raws if r[4] is not None])) if any(r[4] is not None for r in raws) else None
    return [RawWindow(t0=t0, t1=t1, blur_var=blur, shake=shake, exposure=exposure,
                      crowd_rel=None if db is None or median_crowd is None else db - median_crowd)
            for t0, t1, blur, exposure, db, shake in raws]


def analyze_photo(path) -> list[RawWindow]:
    with Image.open(path) as im:
        gray = _gray(np.asarray(im.convert("L")))
    return [RawWindow(t0=0.0, t1=0.0, blur_var=blur_var(gray), shake=None, exposure=exposure_score(gray), crowd_rel=None)]


# --- normalisation on the concert's percentiles (10 §9) -----------------------------------

def _norm(x: float, lo: float, hi: float) -> float:
    return float(np.clip((x - lo) / (hi - lo), 0.0, 1.0))


def _percentiles(values: list[float]) -> tuple[float, float] | None:
    if len(values) < 3:
        return None
    lo, hi = np.percentile(values, [5, 95])
    return (float(lo), float(hi)) if hi - lo > MIN_SPREAD else None


def quality(blur: float, shake: float | None, exposure: float) -> float:
    """quality = 0.5*(1 - blur) + 0.3*(1 - shake) + 0.2*exposure (10 §9); a photo has no shake."""
    return 0.5 * (1 - blur) + 0.3 * (1 - (shake or 0.0)) + 0.2 * exposure


@dataclass(frozen=True)
class Scores:
    blur: float
    shake: float | None
    exposure: float
    quality: float
    crowd_volume: float | None


def normalize_concert(windows: list[RawWindow]) -> list[Scores]:
    """Scores in [0, 1] for every window of the concert, on the concert's 5th-95th percentiles."""
    logs = [float(np.log1p(w.blur_var)) for w in windows]
    p_blur = _percentiles(logs)
    p_shake = _percentiles([w.shake for w in windows if w.shake is not None])
    p_crowd = _percentiles([w.crowd_rel for w in windows if w.crowd_rel is not None])
    out = []
    for w, lg in zip(windows, logs):
        sharp = _norm(lg, *p_blur) if p_blur else float(np.clip(lg / BLUR_REF_LOG, 0.0, 1.0))
        blur = 1.0 - sharp
        shake = None
        if w.shake is not None:
            shake = _norm(w.shake, *p_shake) if p_shake else float(np.clip(w.shake / SHAKE_REF, 0.0, 1.0))
        crowd = None
        if w.crowd_rel is not None:
            crowd = _norm(w.crowd_rel, *p_crowd) if p_crowd else 0.5
        out.append(Scores(blur=blur, shake=shake, exposure=w.exposure, quality=quality(blur, shake, w.exposure),
                          crowd_volume=crowd))
    return out

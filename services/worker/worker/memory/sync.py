"""Audio sync of a clip against the reference songs (10 §8.1, TMI-07).

Features (chroma + onset, worker.memory.features) are precomputed for songs by analyze_song. The clip is
cross-correlated against each candidate song over every lag where at least 70% of the clip overlaps the song;
the best lag is refined to sub-frame precision with a parabola, and the confidence comes from how far the peak
stands out of the correlation curve: z = (max - median) / std, confidence = clamp((z - 4) / 8, 0, 1).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.signal import correlate

from worker.memory.features import SyncFeatures, features, frames_to_seconds  # noqa: F401  (features re-exported)

CHROMA_WEIGHT = 0.7
ONSET_WEIGHT = 0.3
MIN_OVERLAP = 0.7  # share of the clip that must overlap the song (partial overlaps at the song's edges)
PLACE_MIN_CONFIDENCE = 0.3  # below this the clip is unplaced (or tried against an anchor, 10 §8.2)
SILENCE_RMS = 1e-3  # below this the clip has no usable audio -> no_audio


@dataclass(frozen=True)
class SyncResult:
    offset_in_song_s: float
    confidence: float
    z: float


def has_audio(y: np.ndarray) -> bool:
    return y.size > 0 and float(np.sqrt(np.mean(np.square(y, dtype=np.float64)))) >= SILENCE_RMS


def correlation_curve(clip: SyncFeatures, song: SyncFeatures) -> tuple[np.ndarray, np.ndarray]:
    """Combined normalised cross-correlation for every allowed lag.

    Returns (lags, curve): lag L means clip frame 0 sits on song frame L (negative = the clip starts
    before the song). Each value is averaged over the overlap, so partial overlaps compare fairly.
    """
    nc, ns = clip.frames, song.frames
    min_overlap = int(np.ceil(MIN_OVERLAP * nc))
    if nc == 0 or ns < min_overlap:
        return np.empty(0, dtype=int), np.empty(0)

    # correlate(song, clip, "full")[k] pairs clip frame 0 with song frame k - (nc - 1)
    chroma = sum(correlate(song.chroma[b], clip.chroma[b], mode="full", method="fft") for b in range(12)) / 12
    onset = correlate(song.onset, clip.onset, mode="full", method="fft")
    lags = np.arange(ns + nc - 1) - (nc - 1)
    overlap = np.minimum(nc, ns - lags) - np.maximum(0, -lags)

    valid = overlap >= min_overlap
    curve = (CHROMA_WEIGHT * chroma[valid] + ONSET_WEIGHT * onset[valid]) / overlap[valid]
    return lags[valid], curve


def confidence_from_curve(curve: np.ndarray) -> tuple[float, float]:
    """(confidence, z) of the curve's peak: z = (max - median) / std, confidence = clamp((z - 4) / 8, 0, 1)."""
    if curve.size < 3:
        return 0.0, 0.0
    std = float(curve.std())
    if std == 0:
        return 0.0, 0.0
    z = (float(curve.max()) - float(np.median(curve))) / std
    return float(np.clip((z - 4) / 8, 0, 1)), z


def _parabolic(curve: np.ndarray, i: int) -> float:
    """Sub-frame offset of the peak at index i, from a parabola through its neighbours."""
    if i == 0 or i == curve.size - 1:
        return 0.0
    left, mid, right = curve[i - 1], curve[i], curve[i + 1]
    denom = left - 2 * mid + right
    return 0.0 if denom == 0 else float(0.5 * (left - right) / denom)


def sync_to_song(clip: SyncFeatures, song: SyncFeatures) -> SyncResult | None:
    """Where the clip starts in the song, or None when the clip can't overlap the song by 70%."""
    lags, curve = correlation_curve(clip, song)
    if curve.size == 0:
        return None
    i = int(np.argmax(curve))
    confidence, z = confidence_from_curve(curve)
    return SyncResult(offset_in_song_s=frames_to_seconds(lags[i] + _parabolic(curve, i)), confidence=confidence, z=z)


def best_song(clip: SyncFeatures, candidates: dict[str, SyncFeatures]) -> tuple[str, SyncResult] | None:
    """The candidate song with the highest confidence (10 §8.1 step 5), or None if none can overlap the clip."""
    results = [(song_id, r) for song_id, feats in candidates.items() if (r := sync_to_song(clip, feats))]
    return max(results, key=lambda pair: pair[1].confidence, default=None)

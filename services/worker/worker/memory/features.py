"""Sync features of an audio signal: chroma (harmony) and onset strength (rhythm), at hop 512 (~23 ms).

Reference songs are featurised once in analyze_song (10 §5 step 4) and saved as `.sync.npz`;
clips are featurised at ingest and cross-correlated against them (10 §8.1, worker.memory.sync).
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import librosa
import numpy as np

SR = 22050
HOP = 512
N_FFT = 2048


@dataclass(frozen=True)
class SyncFeatures:
    chroma: np.ndarray  # (12, T), frames L2-normalised, mean frame removed, unit variance
    onset: np.ndarray  # (T,), zero mean, unit variance

    @property
    def frames(self) -> int:
        return self.onset.shape[0]

    def save(self, path: str | Path) -> None:
        np.savez_compressed(path, chroma=self.chroma, onset=self.onset)

    @classmethod
    def load(cls, path) -> SyncFeatures:
        with np.load(path) as f:
            return cls(chroma=f["chroma"], onset=f["onset"])


def frames_to_seconds(frames: float) -> float:
    return frames * HOP / SR


def features(y: np.ndarray, sr: int = SR) -> SyncFeatures:
    if sr != SR:
        y = librosa.resample(y, orig_sr=sr, target_sr=SR)
    chroma = librosa.feature.chroma_stft(y=y, sr=SR, hop_length=HOP, n_fft=N_FFT, norm=None)
    chroma = chroma / (np.linalg.norm(chroma, axis=0, keepdims=True) + 1e-9)
    chroma = chroma - chroma.mean(axis=1, keepdims=True)
    chroma = chroma / (chroma.std() + 1e-9)
    onset = librosa.onset.onset_strength(y=y, sr=SR, hop_length=HOP)
    onset = (onset - onset.mean()) / (onset.std() + 1e-9)
    n = min(chroma.shape[1], onset.shape[0])
    return SyncFeatures(chroma=chroma[:, :n].astype(np.float32), onset=onset[:n].astype(np.float32))

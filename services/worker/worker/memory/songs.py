"""Reference song analysis (10 §5, TMI-01): tempo, beats, downbeats, sections.

Sections: manual annotation first (`sections_source = 'manual'`), then allin1 if installed and enabled,
otherwise none (the reason is kept in `notes`). Beats: allin1 when it ran, otherwise librosa.
"""
from __future__ import annotations

import os

import librosa
import numpy as np

from worker.memory.features import HOP, SR

SECTION_LABELS = {"intro", "verse", "chorus", "bridge", "outro", "break", "inst", "solo", "start", "end"}


def allin1_enabled() -> bool:
    if os.environ.get("ALLIN1_ENABLED", "1") == "0":
        return False
    try:
        import allin1  # noqa: F401
    except ImportError:
        return False
    return True


def validate_sections(sections: list[dict], duration_s: float | None = None) -> list[dict]:
    """Manual sections (02 §5.5): ordered, non-overlapping, known labels."""
    out, prev_end = [], 0.0
    for s in sections:
        start, end, label = float(s["start"]), float(s["end"]), str(s["label"])
        if end <= start or start < prev_end - 1e-6 or label not in SECTION_LABELS:
            raise ValueError(f"bad section: {s}")
        if duration_s is not None and end > duration_s + 1.0:
            raise ValueError(f"section past the end of the song: {s}")
        out.append({"start": start, "end": end, "label": label})
        prev_end = end
    return out


def downbeats_from_beats(beats: np.ndarray, onset: np.ndarray, beats_per_bar: int = 4) -> np.ndarray:
    """4/4 assumption: the downbeat phase is the one whose beats carry the most onset energy."""
    if beats.size < beats_per_bar:
        return beats[:1]
    frames = np.clip(librosa.time_to_frames(beats, sr=SR, hop_length=HOP), 0, onset.size - 1)
    phase = max(range(beats_per_bar), key=lambda p: onset[frames[p::beats_per_bar]].mean())
    return beats[phase::beats_per_bar]


def librosa_beats(y: np.ndarray) -> tuple[float, np.ndarray, np.ndarray]:
    onset = librosa.onset.onset_strength(y=y, sr=SR, hop_length=HOP)
    tempo, frames = librosa.beat.beat_track(onset_envelope=onset, sr=SR, hop_length=HOP)
    beats = librosa.frames_to_time(frames, sr=SR, hop_length=HOP)
    return float(np.atleast_1d(tempo)[0]), beats, downbeats_from_beats(beats, onset)


def allin1_analysis(path: str) -> dict:  # pragma: no cover - needs allin1 (torch + NATTEN)
    import allin1
    r = allin1.analyze(path)
    return {"bpm": float(r.bpm), "beats": list(map(float, r.beats)), "downbeats": list(map(float, r.downbeats)),
            "sections": [{"start": float(s.start), "end": float(s.end), "label": s.label} for s in r.segments]}


def analyze(y: np.ndarray, manual: dict | None = None, audio_path: str | None = None) -> dict:
    """analysis.json content for a mono 22.05 kHz signal; `manual` is the parsed sections file, if any."""
    duration = y.size / SR
    notes: list[str] = []
    result: dict | None = None
    if audio_path and allin1_enabled():
        try:
            result = allin1_analysis(audio_path)
            result["sections_source"] = "allin1"
        except Exception as exc:  # fall back to librosa, keep the reason
            notes.append(f"allin1 failed: {type(exc).__name__}: {exc}")
    if result is None:
        bpm, beats, downbeats = librosa_beats(y)
        result = {"bpm": bpm, "beats": beats.round(4).tolist(), "downbeats": downbeats.round(4).tolist(),
                  "sections": [], "sections_source": None}
        if not manual:
            notes.append("no manual sections and allin1 unavailable: sections left empty")
    if manual:
        result["sections"] = validate_sections(manual["sections"], duration)
        result["sections_source"] = "manual"
        if manual.get("bpm"):
            result["bpm"] = float(manual["bpm"])
    result["bpm"] = round(result["bpm"], 2)
    result["duration_s"] = round(duration, 3)
    result["notes"] = notes
    return result

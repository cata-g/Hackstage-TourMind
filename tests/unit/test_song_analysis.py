"""TMI-01 on synthetic audio: librosa beats/downbeats, manual sections priority, missing-sections note (10 §5)."""
import numpy as np
import pytest

from tests.support.audio import make_song
from worker.memory.songs import analyze, downbeats_from_beats, validate_sections

BPM = 124.0
MANUAL = {"bpm": 124, "sections": [{"start": 0.0, "end": 12.4, "label": "intro"},
                                   {"start": 12.4, "end": 41.2, "label": "verse"},
                                   {"start": 41.2, "end": 70.1, "label": "chorus"}]}


@pytest.fixture(scope="module")
def song():
    return make_song(seed=4, duration_s=75.0, bpm=BPM)


@pytest.fixture(autouse=True)
def no_allin1(monkeypatch):
    monkeypatch.setenv("ALLIN1_ENABLED", "0")


def test_librosa_beats_follow_the_tempo(song):
    a = analyze(song)
    assert abs(a["bpm"] - BPM) / BPM < 0.05
    assert np.median(np.diff(a["beats"])) == pytest.approx(60 / BPM, abs=0.02)
    assert set(a["downbeats"]) <= set(a["beats"])
    assert len(a["downbeats"]) == pytest.approx(len(a["beats"]) / 4, abs=1)
    assert a["duration_s"] == pytest.approx(75.0, abs=0.01)


def test_manual_sections_take_priority(song):
    a = analyze(song, manual=MANUAL)
    assert a["sections_source"] == "manual"
    assert a["sections"] == MANUAL["sections"]
    assert a["bpm"] == 124.0
    assert a["notes"] == []


def test_no_sections_without_allin1_or_manual_keeps_the_reason(song):
    a = analyze(song)
    assert a["sections"] == [] and a["sections_source"] is None
    assert any("sections left empty" in n for n in a["notes"])


@pytest.mark.parametrize("bad", [
    [{"start": 0, "end": 10, "label": "verse"}, {"start": 8, "end": 20, "label": "chorus"}],  # overlap
    [{"start": 0, "end": 10, "label": "drop"}],  # unknown label
    [{"start": 5, "end": 5, "label": "intro"}],  # empty
])
def test_bad_manual_sections_are_rejected(bad):
    with pytest.raises(ValueError):
        validate_sections(bad)


def test_downbeat_phase_follows_the_accents():
    beats = np.arange(16) * 0.5
    onset = np.full(400, 0.1)
    for t in beats[1::4]:  # accents on beats 1, 5, 9, 13
        onset[int(t * 22050 / 512)] = 5.0
    assert downbeats_from_beats(beats, onset).tolist() == beats[1::4].tolist()

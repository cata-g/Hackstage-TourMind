"""TC-TMM-03 (cut points on real downbeats), TC-TMM-04 (poster source choice) · TMM-09 (11 §10.5-§10.6)."""
import copy
import json
from pathlib import Path

import pytest

from worker.montage import poster
from worker.montage.props import (build_props, bucket_key, overlay_key, snap_to_beat, split_bucket_key,
                                  timeline_beats, validate_props)

EXAMPLES = Path(__file__).resolve().parents[2] / "contracts" / "json" / "examples"
FPS = 30


def downbeats(start=0.0, n=40):
    """A song that is NOT at a fixed BPM: the bar length drifts from 1.80 s to 2.05 s (a live drummer)."""
    out, t = [], start
    for i in range(n):
        out.append(round(t, 4))
        t += 1.80 + 0.25 * i / n
    return out


def edl_with_shots(starts, kinds=None):
    edl = json.loads((EXAMPLES / "edl.valid.json").read_text(encoding="utf-8"))
    base_video, base_photo = edl["shots"][0], edl["shots"][1]
    edl["shots"] = [copy.deepcopy((kinds[i] == "photo" and base_photo) or base_video) | {"start_s": s}
                    for i, s in enumerate(starts)] if kinds else [copy.deepcopy(base_video) | {"start_s": s} for s in starts]
    return edl


def test_tc_tmm_03_cut_points_fall_on_the_real_downbeats():
    song_downbeats = downbeats()
    origin = song_downbeats[3]  # the segment starts on a downbeat of the song
    beats = timeline_beats(song_downbeats, origin, 45.0)
    # the director's slot starts are close to the downbeats, but not exact (ms of jitter, rounding of the grid)
    jitter = [0.0, 0.06, -0.05, 0.07, -0.04, 0.03, 0.05]
    starts = [beats[i] + jitter[i] if i else 0.0 for i in range(7)]
    edl = edl_with_shots(starts)
    cuts = {i: f"concerts/c/cuts/e/{i}.mp4" for i in range(7)}
    props = build_props(edl, cut_keys=cuts, photo_keys={}, audio_key="concerts/c/renders/a.wav",
                        audio_duration_s=45.0, timeline_beat_times=beats)
    frames = [s["start_frame"] for s in props["shots"]]
    assert frames[0] == 0
    for f in frames[1:]:
        nearest = min(beats, key=lambda b: abs(b - f / FPS))
        assert abs(f - nearest * FPS) <= 1.0, (f, nearest * FPS)  # within 1 frame of a downbeat
    # a fixed 120 BPM grid would be off by whole beats late in the song: the real grid is what is followed
    assert max(abs(f / FPS - round(f / FPS * 2) / 2) for f in frames[3:]) > 0.05


def test_shots_are_contiguous_and_fill_the_audio():
    beats = timeline_beats(downbeats(), 0.0, 45.0)
    edl = edl_with_shots([0.0, beats[1], beats[3], beats[5]], kinds=["video", "photo", "video", "photo"])
    props = build_props(edl, cut_keys={0: "k/0", 2: "k/2"}, photo_keys={edl["shots"][1]["media_id"]: "derived/p.jpg"},
                        audio_key="a.wav", audio_duration_s=45.0, timeline_beat_times=beats)
    shots = props["shots"]
    assert all(a["start_frame"] + a["duration_frames"] == b["start_frame"] for a, b in zip(shots, shots[1:]))
    assert shots[-1]["start_frame"] + shots[-1]["duration_frames"] == 45 * FPS
    assert [s["kind"] for s in shots] == ["video", "photo", "video", "photo"]
    assert shots[0]["src_key"] == "renders/k/0" and shots[1]["src_key"] == "derived/p.jpg"


def test_props_match_the_contract_and_missing_assets_default_to_nothing():
    beats = timeline_beats(downbeats(), 0.0, 45.0)
    edl = edl_with_shots([0.0, beats[2]])
    props = build_props(edl, cut_keys={0: "k/0", 1: "k/1"}, photo_keys={}, audio_key="a.wav", audio_duration_s=45.0,
                        timeline_beat_times=beats)
    assert "overlay" not in props  # no overlay asset: the composition draws none (neutral default)
    assert props["audio"] == {"key": "renders/a.wav", "start_s": 0.0, "duration_s": 45.0, "gain_db": 0.0}
    assert props["cards"]["outro"]["lines"]  # the end card is carried over from the EDL
    with pytest.raises(ValueError, match="schema"):
        validate_props({**props, "fps": 0})


def test_overlay_key_follows_the_target_format():
    avail = {"overlay_9x16.png"}
    assert overlay_key("t1", 1080, 1920, avail) == "assets/tours/t1/assets/overlay_9x16.png"
    assert overlay_key("t1", 1920, 1080, avail) is None  # the 16:9 overlay is missing


def test_snap_only_to_a_nearby_beat():
    beats = [0.0, 2.0, 4.0, 6.0, 20.0]  # a gap in the grid after 6 s (no downbeats detected)
    assert snap_to_beat(2.3, beats) == 2.0
    assert snap_to_beat(12.0, beats) == 12.0  # more than half a beat from every beat: left alone
    assert snap_to_beat(1.0, []) == 1.0


def test_bucket_key_roundtrip():
    assert split_bucket_key(bucket_key("renders", "concerts/c/x.mp4")) == ("renders", "concerts/c/x.mp4")


def cand(media, kind, quality, faces=0):
    return poster.PosterCandidate(media, kind, quality, faces, f"derived/{media}.jpg")


def test_tc_tmm_04_poster_uses_the_best_photo_of_the_fan():
    pick = poster.choose_source([cand("p1", "photo", 0.80), cand("p2", "photo", 0.74, faces=2),
                                 cand("f1", "frame", 0.99, faces=4)])
    assert pick.media_id == "p2"  # 0.74 + 2 faces beats 0.80; a frame never beats a photo


def test_poster_falls_back_to_the_best_frame_without_photos():
    assert poster.choose_source([cand("f1", "frame", 0.6), cand("f2", "frame", 0.7)]).media_id == "f2"
    assert poster.choose_source([]) is None


def test_poster_request_shape():
    req = poster.build_request(cand("p1", "photo", 0.8), tour_name="Ecou", city="Cluj-Napoca",
                               date_label="27.02.2027", output_key="concerts/c/renders/p.jpg")
    assert req["kind"] == "poster" and req["output_key"] == "renders/concerts/c/renders/p.jpg"
    assert (req["props"]["width"], req["props"]["height"]) == (1080, 1350)
    assert "template" not in req["props"]  # neutral template

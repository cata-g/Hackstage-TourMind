"""The short aftermovie (variant `short`): a 15 s 9:16 story on the song's hook that shows every processed file once."""
from montage.candidates import gather_candidates
from montage.graph import target_for
from montage.segment import short_segment
from montage.slots import build_even_slots
from montage.types import Section, SongTimeline
from tests.support.montage_data import clip, photo, reaction_bins

BPM = 117.0
BEAT = 60.0 / BPM
SONG = SongTimeline(song_id="s", ref="s", title="Dynamite", bpm=BPM, duration_s=200.0, start_t=None,
                    beats=tuple(i * BEAT for i in range(int(200 / BEAT))),
                    downbeats=tuple(i * BEAT for i in range(0, int(200 / BEAT), 4)),
                    sections=(Section(0.0, 40.0, "verse"), Section(40.0, 70.0, "chorus"), Section(70.0, 200.0, "verse")))


def test_the_segment_is_15_s_from_the_first_chorus_on_beats():
    seg = short_segment(SONG)
    assert seg.start_s <= 40.0 and 40.0 - seg.start_s < 4 * BEAT  # the downbeat at or before the chorus
    assert abs((seg.end_s - seg.start_s) - 15.0) <= BEAT / 2
    assert any(abs(seg.end_s - b) < 1e-9 for b in SONG.beats)


def test_one_slot_per_file_filling_the_segment():
    seg = short_segment(SONG)
    slots = build_even_slots(SONG, seg, 15)
    assert len(slots) == 15
    assert slots[0].start_s == seg.start_s and abs(slots[-1].end_s - seg.end_s) < 1e-9
    assert all(a.end_s == b.start_s for a, b in zip(slots, slots[1:]))
    assert {s.beats for s in slots} <= {1, 2, 3}


def test_every_file_is_a_first_choice_once():
    seg = short_segment(SONG)
    media = [clip(f"v{i}", f"fan{i}", 0, 20) for i in range(5)] + [photo(f"p{i}", f"pf{i}", 5) for i in range(10)]
    slots = build_even_slots(SONG, seg, len(media))
    got = gather_candidates(media, slots, reaction_bins(), mode="tour", output="aftermovie", variant="short")
    firsts = [got.candidates[str(s.slot)][0]["media"] for s in slots]
    assert sorted(firsts) == sorted(m.media_id for m in media)


def test_the_story_is_9_16():
    assert (target_for("aftermovie", "short")["width"], target_for("aftermovie", "short")["height"]) == (1080, 1920)
    assert target_for("aftermovie")["width"] == 1920

"""TC-TMM-08, TC-TMM-09, TC-TMM-10 (candidates part) · TMM-04: consent, hidden media and the director input, on real rows.

Personas as in 02 §6.1: ana, mihai, ioana, radu, fara-promo (no optional consent) and the photographer. The
EDL-level versions of TC-TMM-08/09 are finished by #27/#29 once the director and the render exist.
"""
import hashlib
import io
import json
import uuid

import psycopg
import pytest
from tourmind_common import keys
from tourmind_common.storage import client_from_env

from montage import graph
from montage.candidates import score
from tests.support.db import db_url, make_concert  # noqa: F401  (fixture)
from tests.support.montage_data import SECTIONS

pytestmark = pytest.mark.integration

START_T = 100.0
SONG_S = 200.0


def _analysis() -> dict:
    return {"bpm": 120.0, "duration_s": SONG_S, "beats": [i * 0.5 for i in range(400)],
            "downbeats": [i * 2.0 for i in range(100)],
            "sections": [{"start": float(a), "end": float(b), "label": label} for label, a, b in SECTIONS],
            "sections_source": "manual", "notes": []}


def _clip(conn, concert, song, fan, song_from, song_to, *, source="fan", hidden=False, quality=0.8, shot=None):
    offset = START_T + song_from
    media = conn.execute(
        "INSERT INTO media (concert_id, fan_id, source, type, storage_key, sha256, mime, size_bytes, status, hidden,"
        " consent_promo, song_id, concert_offset_s, offset_in_song_s, duration_s, sync_method, sync_confidence)"
        " VALUES (%s, %s, %s, 'video', %s, %s, 'video/mp4', 1, 'placed', %s, %s, %s, %s, %s, %s, 'audio_song', 0.9)"
        " RETURNING id",
        (concert, fan["id"], source, f"k/{uuid.uuid4()}", uuid.uuid4().hex, hidden, fan["promo"], song, offset,
         song_from, song_to - song_from)).fetchone()[0]
    for k in range(int((song_to - song_from) // 2)):
        conn.execute("INSERT INTO media_windows (media_id, concert_id, t0, t1, concert_t0, song_id, quality, shot_type)"
                     " VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                     (media, concert, k * 2.0, k * 2.0 + 2.0, offset + k * 2.0, song, quality, shot))
    return str(media)


@pytest.fixture(scope="module")
def world(db_url):
    mc = client_from_env()
    if not mc.bucket_exists("reference"):
        mc.make_bucket("reference")
    with psycopg.connect(db_url, autocommit=True) as conn:
        concert = make_concert(conn)
        conn.execute("UPDATE concerts SET data_label = 'real' WHERE id = %s", (concert,))
        tour = str(conn.execute("SELECT tour_id FROM concerts WHERE id = %s", (concert,)).fetchone()[0])
        song = str(conn.execute(
            "INSERT INTO songs (tour_id, ref, title, duration_s, tempo, bpm) VALUES (%s, 'live-1', 'Ecou', %s, 'up', 120)"
            " RETURNING id", (tour, SONG_S)).fetchone()[0])
        conn.execute("UPDATE tours SET aftermovie_song_id = %s WHERE id = %s", (song, tour))
        conn.execute("INSERT INTO setlist_performed (concert_id, position, song_id, start_t, end_t, source)"
                     " VALUES (%s, 1, %s, %s, %s, 'seed')", (concert, song, START_T, START_T + SONG_S))
        key = keys.song_analysis_key(tour, song)
        body = json.dumps(_analysis()).encode()
        mc.put_object("reference", key, io.BytesIO(body), length=len(body), content_type="application/json")
        conn.execute("UPDATE songs SET analysis_key = %s WHERE id = %s", (key, song))

        fans = {}
        for name, promo in (("ana", True), ("mihai", True), ("ioana", True), ("radu", True), ("fara-promo", False)):
            fan = conn.execute(
                "INSERT INTO fans (concert_id, token_hash, consent_processing_at, consent_promo, consent_version)"
                " VALUES (%s, %s, now(), %s, 'v1') RETURNING id",
                (concert, hashlib.sha256(f"{name}{uuid.uuid4()}".encode()).hexdigest(), promo)).fetchone()[0]
            fans[name] = {"id": str(fan), "promo": promo}
        pro = {"id": None, "promo": True}

        media = {
            "ana": _clip(conn, concert, song, fans["ana"], 20, 100, shot="crowd"),
            "mihai": _clip(conn, concert, song, fans["mihai"], 0, 200, shot="stage_wide"),
            "ioana": _clip(conn, concert, song, fans["ioana"], 40, 160, shot="crowd_singing"),
            "radu": _clip(conn, concert, song, fans["radu"], 100, 160),
            "fara-promo": _clip(conn, concert, song, fans["fara-promo"], 20, 100, quality=0.95),
            "pro": _clip(conn, concert, song, pro, 0, 200, source="pro", shot="stage_close"),
        }
        for k in range(20):  # the reaction curve: a peak of 0.95 at song time 130-140 (second chorus)
            t = START_T + k * 10.0
            conn.execute("INSERT INTO reaction_timeline (concert_id, t, song_id, reaction, n_sources, confidence)"
                         " VALUES (%s, %s, %s, %s, 6, 'high')", (concert, t, song, 0.95 if k in (13, 14) else 0.4))
    return {"concert": concert, "song": song, "fans": fans, "media": media, "mc": mc, "db_url": db_url}


def run(world, kind, fan=None):
    with psycopg.connect(world["db_url"], autocommit=True) as conn:
        return graph.run(conn, world["mc"], concert_id=world["concert"], kind=kind,
                         fan_id=None if fan is None else world["fans"][fan]["id"])


def used(state) -> set[str]:
    return {c["media"] for cands in state["director_input"]["candidates"].values() for c in cands}


def test_tc_tmm_10_director_input_of_ana_is_valid_ids_only_and_best_first(world):
    state = run(world, "personal_clip", "ana")
    di = state["director_input"]
    graph.validate("director_input", di)  # also done inside the graph; here it is the assertion under test
    assert (di["mode"], di["output"]) == ("fan", "personal_clip")
    assert di["rules"] == {"max_uses_per_media": 3, "photo_share_max": 0.2, "own_share_min": 0.6}
    assert di["audio"] == {"kind": "live", "song": "Ecou", "bpm": 120.0}

    text = json.dumps(di)
    for name in world["fans"]:  # people never reach the LLM: persona names and fan ids are absent, only media ids
        assert name not in text and world["fans"][name]["id"] not in text
    assert all(c["media"] in set(world["media"].values()) for cs in di["candidates"].values() for c in cs)
    assert all(set(c) <= {"cand", "media", "type", "own", "shot", "quality", "reaction", "source"}
               for cs in di["candidates"].values() for c in cs)

    for slot_no, cands in di["candidates"].items():
        section = next(s["section"] for s in di["slots"] if str(s["slot"]) == slot_no)
        scores = [score(quality=c["quality"], reaction=c["reaction"], section=section, shot=c["shot"],
                        source=c["source"], own=c["own"]) for c in cands]
        assert scores == pytest.approx(sorted(scores, reverse=True), abs=1e-3)  # the first candidate scores highest
        assert len(cands) <= 5
    seg = state["segment"]
    assert 30 <= seg.duration_s <= 60 and seg.rule == "share"


def test_tc_tmm_08_fara_promo_never_in_tour_results_nor_in_anas_clip_but_in_her_own(world):
    hers = world["media"]["fara-promo"]
    assert hers not in used(run(world, "personal_clip", "ana"))
    assert hers not in used(run(world, "teaser"))  # mode tour
    assert hers not in used(run(world, "aftermovie"))  # mode tour, on the soundtrack

    own = run(world, "personal_clip", "fara-promo")
    assert hers in used(own)  # in her personal clip her own frames are in, consent or not
    assert all(c["own"] for cs in own["director_input"]["candidates"].values() for c in cs if c["media"] == hers)
    others = used(own) - {hers}
    assert others and others <= {m for n, m in world["media"].items() if n != "fara-promo"}  # others' angles: consent given


def test_a_non_consenting_fan_never_leaks_into_another_fans_clip(world):
    """A second persona without the optional consent: her frames are in her own clip only (01 §5)."""
    with psycopg.connect(world["db_url"], autocommit=True) as conn:
        fan = conn.execute(
            "INSERT INTO fans (concert_id, token_hash, consent_processing_at, consent_promo, consent_version)"
            " VALUES (%s, %s, now(), false, 'v1') RETURNING id",
            (world["concert"], hashlib.sha256(uuid.uuid4().bytes).hexdigest())).fetchone()[0]
        mine = _clip(conn, world["concert"], world["song"], {"id": fan, "promo": False}, 30, 110, quality=0.99)
    for other in ("ana", "mihai"):
        assert mine not in used(run(world, "personal_clip", other))
    for kind in ("teaser", "aftermovie"):
        assert mine not in used(run(world, kind))
    with psycopg.connect(world["db_url"], autocommit=True) as conn:
        cons = conn.execute("SELECT consent_promo FROM media WHERE id = %s", (mine,)).fetchone()[0]
    assert cons is False  # the media row carries the fan's choice, copied at upload (10 §6)


def test_tc_tmm_09_a_hidden_clip_is_in_no_new_input(world):
    mihai = world["media"]["mihai"]
    assert mihai in used(run(world, "aftermovie")) or mihai in used(run(world, "personal_clip", "ana"))  # visible first
    with psycopg.connect(world["db_url"], autocommit=True) as conn:
        conn.execute("UPDATE media SET hidden = true WHERE id = %s", (mihai,))
    try:
        for kind, fan in (("aftermovie", None), ("personal_clip", "ana"), ("teaser", None)):
            assert mihai not in used(run(world, kind, fan)), kind
    finally:
        with psycopg.connect(world["db_url"], autocommit=True) as conn:
            conn.execute("UPDATE media SET hidden = false WHERE id = %s", (mihai,))


def test_teaser_and_aftermovie_inputs_validate_and_use_the_right_audio(world):
    teaser = run(world, "teaser")
    assert teaser["director_input"]["audio"]["kind"] == "live"
    assert all("concert_t" in s for s in teaser["director_input"]["slots"])
    assert teaser["segment"].duration_s == pytest.approx(12.0)
    assert teaser["segment"].start_s <= 135 <= teaser["segment"].end_s  # the moment of the night: 0.95 at 130-140

    after = run(world, "aftermovie")
    di = after["director_input"]
    # the reuse limit grows with slots per file (an even spread on the whole soundtrack), never below the spec's 2
    assert di["audio"]["kind"] == "soundtrack" and di["rules"]["max_uses_per_media"] >= 2
    assert all("concert_t" not in s for s in di["slots"])
    assert 150 <= after["segment"].end_s <= 210 and after["segment"].start_s == 0.0
    assert len(di["slots"]) > 20


def test_a_fan_without_recognised_clips_gets_a_reason_not_a_crash(world):
    with psycopg.connect(world["db_url"], autocommit=True) as conn:
        stranger = conn.execute(
            "INSERT INTO fans (concert_id, token_hash, consent_processing_at, consent_promo, consent_version)"
            " VALUES (%s, %s, now(), true, 'v1') RETURNING id",
            (world["concert"], hashlib.sha256(uuid.uuid4().bytes).hexdigest())).fetchone()[0]
        with pytest.raises(graph.NoMaterial) as exc:
            graph.run(conn, world["mc"], concert_id=world["concert"], kind="personal_clip", fan_id=str(stranger))
    assert exc.value.reason.startswith("no_placed_clip")


def test_slots_without_any_covering_clip_are_reported(world):
    state = run(world, "personal_clip", "radu")  # Radu filmed 100-160 only, but others cover most of it
    covered = set(state["director_input"]["candidates"])
    assert covered | {str(n) for n in state["uncovered_slots"]} == {str(s["slot"]) for s in state["director_input"]["slots"]}

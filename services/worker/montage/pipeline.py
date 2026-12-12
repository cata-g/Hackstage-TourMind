"""One result from start to file (11 §4): graph → director → EDL → cuts → audio → Remotion render.

`make_result` is shared by the official results (`montage_tour`, #30) and the personal clip (`montage_fan`, #29).
It writes the `edl` and `renders` rows; a result that cannot be made leaves a `failed` render with the reason.
"""
from __future__ import annotations

import logging
import tempfile
import uuid
from datetime import date
from pathlib import Path

import psycopg
from minio.error import S3Error
from psycopg.types.json import Jsonb
from tourmind_common import keys

from montage import graph as montage_graph
from montage import render_client
from montage.audio import ClipInfo, normalise_audio, plan_audio
from montage.director import direct
from montage.edl import EdlContext, build_edl
from montage.precut import MediaSource, delete_cuts, precut_edl
from montage.props import bucket_key, build_props, overlay_key, timeline_beats

log = logging.getLogger("montage.pipeline")

SOUNDTRACK_KINDS = {"aftermovie"}  # 11 §2: the teaser's default variant and the personal clip use live sound
FINAL_STATUS = {"tour": "draft", "fan": "ready"}  # official results wait for approval (11 §12)
OUTRO_S = {"aftermovie": 3.0, "teaser": 3.0, "personal_clip": 2.5}
AUDIO_BUCKET = {"studio": "reference", "soundtrack": "reference", "fan_clip": "derived"}


def _concert_card(conn, concert_id: str) -> tuple[str, str, str, str]:
    """(tour name, artist, city, dd.mm.yyyy) of a concert, for the end cards."""
    row = conn.execute(
        "SELECT t.name, t.artist_name, v.city, c.date FROM concerts c JOIN tours t ON t.id = c.tour_id"
        " JOIN venues v ON v.id = c.venue_id WHERE c.id = %s", (concert_id,)).fetchone()
    tour, artist, city, day = row
    return tour, artist, city, day.strftime("%d.%m.%Y")


def next_concert(conn, concert_id: str, today: date) -> str | None:
    """11 §3: the teaser promotes the tour's next concert after today."""
    row = conn.execute(
        "SELECT n.id FROM concerts c JOIN concerts n ON n.tour_id = c.tour_id"
        " WHERE c.id = %s AND n.date > %s AND n.id <> c.id ORDER BY n.date LIMIT 1", (concert_id, today)).fetchone()
    return str(row[0]) if row else None


def _cards(conn, kind: str, concert_id: str, target_concert_id: str | None) -> dict:
    tour, artist, city, day = _concert_card(conn, concert_id)
    if kind == "teaser":
        if target_concert_id:
            _, _, t_city, t_day = _concert_card(conn, target_concert_id)
            lines = [f"{t_city} · {t_day}", "Bilete: în bio"]
        else:  # the last concert of the tour (11 §5.3)
            lines = [f"Mulțumim, {city}!"]
    else:
        lines = [f"{tour} · {artist}", f"{city} · {day}"]
    return {"outro": {"lines": lines, "duration_s": OUTRO_S[kind]}}


def _song_audio_key(conn, song_id: str) -> str:
    row = conn.execute("SELECT reference_audio_key FROM songs WHERE id = %s", (song_id,)).fetchone()
    if not row or not row[0]:
        raise montage_graph.NoMaterial("no_reference_audio: the song has no reference recording")
    return row[0]


def _media_rows(conn, media_ids: list[str]) -> dict[str, dict]:
    rows = conn.execute(
        "SELECT id, type, storage_key, proxy_key, audio_key, sync_method FROM media WHERE id = ANY(%s::uuid[])",
        (media_ids,))
    return {str(r[0]): {"type": r[1], "storage_key": r[2], "proxy_key": r[3], "audio_key": r[4], "sync_method": r[5]}
            for r in rows}


def _assets(mc, tour_id: str) -> set[str]:
    try:
        return {o.object_name.rsplit("/", 1)[-1]
                for o in mc.list_objects("assets", prefix=f"tours/{tour_id}/assets/", recursive=True)}
    except S3Error:
        return set()


def _audio_plan(state, conn, song_key: str):
    kind, song, segment, ctx = state["kind"], state["song"], state["segment"], state["ctx"]
    duration = segment.end_s - segment.start_s
    if kind in SOUNDTRACK_KINDS:
        return plan_audio(mode="soundtrack", clips=[], song_key=song_key, song_start_s=segment.start_s,
                          duration_s=duration)
    lo = (song.start_t or 0.0) + segment.start_s
    hi = (song.start_t or 0.0) + segment.end_s
    used = {c["media"] for cands in state["director_input"]["candidates"].values() for c in cands}
    rows = _media_rows(conn, list(used))
    clips = [ClipInfo(media_id=m.media_id, sync_method=rows[m.media_id]["sync_method"],
                      sync_confidence=m.sync_confidence,
                      covers_segment=(m.concert_offset_s is not None and m.duration_s is not None
                                      and m.concert_offset_s <= lo and m.concert_offset_s + m.duration_s >= hi),
                      audio_key=rows[m.media_id]["audio_key"])
             for m in ctx.media if m.media_id in used and m.type == "video"]
    plan = plan_audio(mode="live", clips=clips, song_key=song_key, song_start_s=segment.start_s, duration_s=duration)
    if plan is None:
        raise montage_graph.NoMaterial("no_audio: no studio match and no single clip covers the segment")
    return plan


def make_result(conn: psycopg.Connection, mc, *, concert_id: str, kind: str, llm=None, fan_id: str | None = None,
                target_concert_id: str | None = None, render_id: str | None = None, variant: str = "default") -> str:
    """Builds and renders one result; returns the render id. Raises on failure after marking the render `failed`."""
    render_id = render_id or str(uuid.uuid4())
    mode = montage_graph.MODES[kind]
    conn.execute(
        "INSERT INTO renders (id, concert_id, fan_id, kind, target_concert_id, status) VALUES (%s, %s, %s, %s, %s,"
        " 'rendering') ON CONFLICT (id) DO UPDATE SET status = 'rendering', error = NULL",
        (render_id, concert_id, fan_id, kind, target_concert_id))
    cut_keys: dict[int, str] = {}
    try:
        state = montage_graph.run(conn, mc, concert_id=concert_id, kind=kind, fan_id=fan_id, variant=variant)
        song, segment, ctx = state["song"], state["segment"], state["ctx"]
        di = state["director_input"]
        participants = {m.media_id: (m.fan_id or m.media_id) for m in ctx.media}
        result = direct(di, llm, participants=participants)

        song_key = _song_audio_key(conn, song.song_id)
        plan = _audio_plan(state, conn, song_key)
        audio = {"source": plan.source, "key": plan.key, "media_id": plan.media_id, "start_s": plan.start_s,
                 "duration_s": plan.duration_s, "fade_in_s": plan.fade_in_s, "fade_out_s": plan.fade_out_s}
        concert_segment = None
        if kind not in SOUNDTRACK_KINDS:
            base = song.start_t or 0.0
            concert_segment = {"song_id": song.song_id, "start_s": round(base + segment.start_s, 3),
                               "end_s": round(base + segment.end_s, 3)}
        refs = state["candidate_refs"]
        record = build_edl(di, result, EdlContext(
            concert_id=concert_id, target={k: v for k, v in state["target"].items()}, audio=audio, fan_id=fan_id,
            target_concert_id=target_concert_id, segment=concert_segment,
            cards=_cards(conn, kind, concert_id, target_concert_id),
            concert_offset_s={m.media_id: m.concert_offset_s for m in ctx.media if m.concert_offset_s is not None},
            src_in_s={cand: ref.src_in_s for cand, ref in refs.items() if ref.src_in_s is not None}))
        edl_id = conn.execute(
            "INSERT INTO edl (concert_id, mode, kind, fan_id, target_concert_id, json, model, prompt_version,"
            " fallback_used, validation) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
            (concert_id, mode, kind, fan_id, target_concert_id, Jsonb(record.json), record.model,
             record.prompt_version, record.fallback_used, Jsonb(record.validation))).fetchone()[0]
        conn.execute("UPDATE renders SET edl_id = %s WHERE id = %s", (edl_id, render_id))

        edl = record.json
        rows = _media_rows(conn, list({s["media_id"] for s in edl["shots"]}))
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            cut_keys = precut_edl(mc, edl, edl_id=str(edl_id), work_dir=work,
                                  media={mid: MediaSource(r["storage_key"]) for mid, r in rows.items()
                                         if r["type"] == "video"})
            photo_keys = {mid: (bucket_key("derived", r["proxy_key"]) if r["proxy_key"]
                                else bucket_key("raw", r["storage_key"]))
                          for mid, r in rows.items() if r["type"] == "photo"}
            src_audio = work / "source_audio"
            mc.fget_object(AUDIO_BUCKET[plan.source], plan.key, str(src_audio))
            wav = normalise_audio(src_audio, work / "audio.wav", plan)
            audio_key = keys.render_key(concert_id, render_id, ".wav")
            mc.fput_object("renders", audio_key, str(wav), content_type="audio/wav")

        target = edl["target"]
        props = build_props(
            edl, cut_keys=cut_keys, photo_keys=photo_keys, audio_key=audio_key, audio_duration_s=plan.duration_s,
            timeline_beat_times=timeline_beats(list(song.beats), segment.start_s, plan.duration_s),
            overlay=overlay_key(ctx.tour_id, target["width"], target["height"], _assets(mc, ctx.tour_id)))
        out_key = keys.render_key(concert_id, render_id, ".mp4")
        done = render_client.render("video", props, bucket_key("renders", out_key))
        conn.execute(
            "UPDATE renders SET storage_key = %s, width = %s, height = %s, duration_s = %s, status = %s, error = NULL"
            " WHERE id = %s", (out_key, done.get("width"), done.get("height"), done.get("duration_s"),
                               FINAL_STATUS[mode], render_id))
        mc.remove_object("renders", audio_key)
        return render_id
    except Exception as exc:
        reason = getattr(exc, "reason", None) or f"{type(exc).__name__}: {exc}"
        conn.execute("UPDATE renders SET status = 'failed', error = %s WHERE id = %s", (reason[:2000], render_id))
        raise
    finally:
        if cut_keys:
            delete_cuts(mc, cut_keys)

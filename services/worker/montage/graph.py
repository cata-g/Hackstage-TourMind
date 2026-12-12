"""Montage graph, first half (11 §4): load_context → select_segment → plan_audio → build_slots → gather_candidates.

The state ends holding a `director_input` validated against `contracts/json/director_input.schema.json`. Extension
points for the next issues (nothing is implemented here):
  * #27 adds `director` → `validate` → `fallback_rules` → `build_edl` after `gather_candidates`;
  * #28 replaces the `plan_audio` stub (studio / fan clip / soundtrack, 11 §9) and adds `precut` and `compose`.
"""
from __future__ import annotations

import json
import math
import os
from functools import lru_cache
from pathlib import Path
from typing import Any, TypedDict

from jsonschema.validators import validator_for
from langgraph.graph import END, START, StateGraph

from montage import segment as seg
from montage.candidates import CandidateRef, gather_candidates, is_eligible
from montage.context import Context, load_context
from montage.slots import build_even_slots
from montage.slots import build_slots as make_slots
from montage.types import LIVE_OUTPUTS, Segment, Slot, SongTimeline

# result sizes (11 §2) and the rules the director must respect (11 §7.1, V3-V6)
TARGETS = {
    "personal_clip": {"width": 1080, "height": 1920, "fps": 30, "min_duration_s": 30, "max_duration_s": 60},
    "teaser": {"width": 1080, "height": 1920, "fps": 30, "min_duration_s": 15, "max_duration_s": 15},
    "aftermovie": {"width": 1920, "height": 1080, "fps": 30, "min_duration_s": 150, "max_duration_s": 210},
}
RULES = {
    "personal_clip": {"max_uses_per_media": 3, "photo_share_max": 0.2},
    "teaser": {"max_uses_per_media": 3, "photo_share_max": 0.3},
    "aftermovie": {"max_uses_per_media": 2, "photo_share_max": 0.3},
}
MODES = {"personal_clip": "fan", "teaser": "tour", "aftermovie": "tour"}


# the short aftermovie: a 15 s story (9:16) that shows every file once
SHORT_TARGET = {"width": 1080, "height": 1920, "fps": 30, "min_duration_s": 10, "max_duration_s": 20}


def target_for(kind: str, variant: str = "default") -> dict:
    """The result size; RENDER_SCALE (e.g. 0.6667 → 720p) makes faster previews on a laptop, the default is full size."""
    target = dict(SHORT_TARGET if (kind, variant) == ("aftermovie", "short") else TARGETS[kind])
    scale = float(os.environ.get("RENDER_SCALE") or 1)
    if scale != 1:
        for k in ("width", "height"):
            target[k] = max(2, 2 * round(target[k] * scale / 2))  # H.264 4:2:0 needs even sizes
    return target


class NoMaterial(Exception):
    """The result cannot be made: a clear reason for the tour manager or the fan (11 §18)."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


class MontageState(TypedDict, total=False):
    concert_id: str
    kind: str
    mode: str
    fan_id: str | None
    variant: str
    target: dict
    ctx: Context
    song: SongTimeline
    segment: Segment
    audio_plan: dict
    slots: list[Slot]
    director_input: dict
    candidate_refs: dict[str, CandidateRef]
    uncovered_slots: list[int]


def contracts_dir() -> Path:
    env = os.environ.get("CONTRACTS_DIR")
    return Path(env) if env else Path(__file__).resolve().parents[3] / "contracts"


@lru_cache
def _validator(name: str):
    schema = json.loads((contracts_dir() / "json" / f"{name}.schema.json").read_text(encoding="utf-8"))
    cls = validator_for(schema)
    return cls(schema, format_checker=cls.FORMAT_CHECKER)


def validate(name: str, data: Any) -> None:
    errors = sorted(_validator(name).iter_errors(data), key=lambda e: [str(p) for p in e.absolute_path])
    if errors:
        raise ValueError(f"{name}: " + "; ".join(f"{'/'.join(map(str, e.absolute_path))}: {e.message}" for e in errors))


def build_graph(conn, mc):
    """The compiled graph; `conn` (psycopg) and `mc` (MinIO client) are the only outside dependencies."""

    def n_load_context(state: MontageState) -> dict:
        return {"ctx": load_context(conn, mc, state["concert_id"]), "mode": MODES[state["kind"]],
                "target": target_for(state["kind"], state.get("variant", "default"))}

    def n_select_segment(state: MontageState) -> dict:
        ctx, kind = state["ctx"], state["kind"]
        if kind == "personal_clip":
            if not state.get("fan_id"):
                raise ValueError("personal_clip needs a fan_id")
            mine = [m for m in ctx.media if m.fan_id == state["fan_id"] and not m.hidden]
            performed = [s for s in ctx.songs.values() if s.start_t is not None]
            picked = seg.select_personal(performed, mine, ctx.bins)
            if picked is None:
                raise NoMaterial("no_placed_clip: none of the fan's clips was recognised in the concert")
            return {"song": picked[0], "segment": picked[1]}
        if kind == "teaser":
            peak = seg.moment_of_night(ctx.bins)
            if peak is None or peak.song_id not in ctx.songs:
                raise NoMaterial("no_moment_of_the_night: no window with enough sources")
            song = ctx.songs[peak.song_id]
            return {"song": song, "segment": seg.teaser_segment(song, peak)}
        if kind == "aftermovie":
            song = ctx.songs.get(ctx.aftermovie_song_id or "")
            if song is None:
                raise NoMaterial("no_soundtrack: the tour has no aftermovie song")
            short = state.get("variant") == "short"
            return {"song": song, "segment": seg.short_segment(song) if short else seg.aftermovie_segment(song)}
        raise ValueError(f"unsupported kind {kind!r}")

    def n_plan_audio(state: MontageState) -> dict:
        # STUB until #28 (11 §9): only what director_input needs. Studio / fan clip / soundtrack planning is #28.
        live = state["kind"] in LIVE_OUTPUTS
        song = state["song"]
        return {"audio_plan": {"kind": "live" if live else "soundtrack", "song": song.title, "bpm": song.bpm,
                               "stub": True}}

    def n_build_slots(state: MontageState) -> dict:
        if (state["kind"], state.get("variant")) == ("aftermovie", "short"):
            usable = [m for m in state["ctx"].media if is_eligible(m, mode=state["mode"], output="aftermovie")]
            slots = build_even_slots(state["song"], state["segment"], len(usable))
        else:
            slots = make_slots(state["song"], state["segment"], live=state["kind"] in LIVE_OUTPUTS)
        if not slots:
            raise NoMaterial("no_slots: the segment holds no bar")
        return {"slots": slots}

    def n_gather_candidates(state: MontageState) -> dict:
        kind, ctx = state["kind"], state["ctx"]
        got = gather_candidates(ctx.media, state["slots"], ctx.bins, mode=state["mode"], output=kind,
                                fan_id=state.get("fan_id"), variant=state.get("variant", "default"))
        if not got.candidates:
            raise NoMaterial("no_candidates: no frame passes the filters for any slot")
        rules = dict(RULES[kind])
        if (kind, state.get("variant")) == ("aftermovie", "short"):
            rules.update(max_uses_per_media=1, photo_share_max=1.0)  # every file once, photos included
        elif kind == "aftermovie":
            # few files must still fill the whole soundtrack: each one may come back as often as an even spread needs
            distinct = {c["media"] for cands in got.candidates.values() for c in cands}
            even = math.ceil(len(state["slots"]) / max(1, len(distinct))) + 1
            rules["max_uses_per_media"] = max(rules["max_uses_per_media"], even)
        if kind == "personal_clip":
            rules["own_share_min"] = seg.own_share_min(state["segment"])
        audio = state["audio_plan"]
        director_input = {
            "mode": state["mode"], "output": kind, "rules": rules,
            "audio": {"kind": audio["kind"], "song": audio["song"], **({"bpm": audio["bpm"]} if audio["bpm"] else {})},
            "slots": [s.to_json() for s in state["slots"]], "candidates": got.candidates}
        validate("director_input", director_input)
        return {"director_input": director_input, "candidate_refs": got.refs, "uncovered_slots": got.uncovered}

    graph = StateGraph(MontageState)
    for name, fn in (("load_context", n_load_context), ("select_segment", n_select_segment),
                     ("plan_audio", n_plan_audio), ("build_slots", n_build_slots),
                     ("gather_candidates", n_gather_candidates)):
        graph.add_node(name, fn)
    graph.add_edge(START, "load_context")
    for a, b in (("load_context", "select_segment"), ("select_segment", "plan_audio"),
                 ("plan_audio", "build_slots"), ("build_slots", "gather_candidates"),
                 ("gather_candidates", END)):
        graph.add_edge(a, b)
    return graph.compile()


def run(conn, mc, *, concert_id: str, kind: str, fan_id: str | None = None, variant: str = "default") -> MontageState:
    """Runs the first half of the montage graph; raises `NoMaterial` with the reason when nothing can be made."""
    return build_graph(conn, mc).invoke({"concert_id": str(concert_id), "kind": kind, "fan_id": fan_id,
                                         "variant": variant})

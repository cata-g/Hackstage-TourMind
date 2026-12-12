"""build_edl (11 §4, §5.5): merges consecutive slots with the same frame into one shot and writes the EDL.

Pure: the `edl` row (json, model, prompt_version, fallback_used, validation) is built here, stored by #29.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping

from llm import schema_errors

from montage.director import DirectorResult, load_schema
from montage.validate import resolve, shots_of

DECIMALS = 3


@dataclass(frozen=True)
class EdlContext:
    """What the director does not know and the graph does (11 §4: load_context, select_segment, plan_audio)."""
    concert_id: str
    target: dict  # {"width", "height", "fps", "min_duration_s"?, "max_duration_s"?}
    audio: dict  # the audio plan (edl.schema.json `audio`)
    fan_id: str | None = None
    target_concert_id: str | None = None
    segment: dict | None = None
    cards: dict | None = None
    # video cuts, 11 §6: src_in = start of the slot in the concert - where the media starts in the concert
    concert_offset_s: Mapping[str, float] = field(default_factory=dict)  # media -> concert_offset_s
    src_in_s: Mapping[str, float] = field(default_factory=dict)  # cand -> explicit start in the original


@dataclass(frozen=True)
class EdlRecord:
    json: dict  # edl.schema.json
    model: str | None
    prompt_version: str
    fallback_used: bool
    validation: dict  # the validation report, edl.validation


def slot_seconds(director_input: dict, slot: dict) -> float:
    """Live sound: the slot's span in the concert. Soundtrack: its beats at the song's tempo."""
    if slot.get("concert_t"):
        return slot["concert_t"][1] - slot["concert_t"][0]
    bpm = director_input["audio"].get("bpm")
    if not bpm:
        raise ValueError(f"slot {slot['slot']} has neither concert_t nor an audio bpm to time it")
    return slot["beats"] * 60.0 / bpm


def build_edl(director_input: dict, result: DirectorResult, ctx: EdlContext) -> EdlRecord:
    chosen, v1 = resolve(director_input, result.output)
    if v1:
        raise ValueError("cannot build an EDL from an output that breaks V1: " + "; ".join(v.text() for v in v1))
    meta = {s["slot"]: s for s in director_input["slots"]}
    # a slot without candidates is a gap: later shots keep their real place on the clock, so sound and picture stay
    # together (a live-sound result is cut from the concert, 11 §9). The renderer (#28) fills the gap.
    clock_at, elapsed = {}, 0.0
    for slot in sorted(meta):
        clock_at[slot] = elapsed
        elapsed += slot_seconds(director_input, meta[slot])
    shots = []
    for shot in shots_of(director_input, chosen):
        first = meta[shot.slots[0]]
        clock = clock_at[shot.slots[0]]
        duration = sum(slot_seconds(director_input, meta[s]) for s in shot.slots)
        src_in = None
        if shot.cand["type"] == "video":
            if shot.cand["cand"] in ctx.src_in_s:
                src_in = ctx.src_in_s[shot.cand["cand"]]
            elif first.get("concert_t") and shot.media in ctx.concert_offset_s:
                src_in = first["concert_t"][0] - ctx.concert_offset_s[shot.media]
            else:
                raise ValueError(f"no cut point for video candidate {shot.cand['cand']} (media {shot.media})")
            if src_in < 0:
                raise ValueError(f"candidate {shot.cand['cand']} starts {-src_in:.2f} s before its media")
            src_in = round(src_in, DECIMALS)
        shots.append({"kind": shot.cand["type"], "media_id": shot.media, "slots": list(shot.slots),
                      "section": shot.section, "start_s": round(clock, DECIMALS),
                      "duration_s": round(duration, DECIMALS), "src_in_s": src_in, "effect": shot.effect})
    edl: dict = {"mode": director_input["mode"], "kind": director_input["output"], "concert_id": ctx.concert_id,
                 "fan_id": ctx.fan_id, "target_concert_id": ctx.target_concert_id, "target": dict(ctx.target),
                 "segment": ctx.segment, "audio": dict(ctx.audio), "shots": shots}
    if ctx.cards:
        edl["cards"] = ctx.cards
    errors = schema_errors(edl, load_schema("edl"))
    if errors:
        raise ValueError("EDL breaks edl.schema.json: " + "; ".join(errors[:5]))
    return EdlRecord(json=edl, model=result.model, prompt_version=result.prompt_version,
                     fallback_used=result.fallback_used, validation=result.report.to_json())

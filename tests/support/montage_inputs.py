"""Synthetic director inputs (11 §7.1) for the montage tests: ids only, no names, at most 5 candidates per slot."""
from __future__ import annotations

import random
import uuid
from dataclasses import dataclass

NAMESPACE = uuid.UUID("00000000-0000-4000-8000-0000000000aa")
CHORUS_START_T = 2671.0


def uid(name: str) -> str:
    return str(uuid.uuid5(NAMESPACE, name))


@dataclass(frozen=True)
class Frame:
    """One candidate frame: a media window that can be chosen in the slots it covers."""
    cand: str
    media: str
    type: str
    own: bool
    shot: str | None
    quality: float
    source: str
    first: int
    last: int


def _candidates(frames: list[Frame], slot: int, rng: random.Random, reaction: float) -> list[dict]:
    out = []
    for f in frames:
        if f.first <= slot <= f.last:
            quality = min(1.0, max(0.0, f.quality + rng.uniform(-0.03, 0.03)))
            out.append({"cand": f.cand, "media": f.media, "type": f.type, "own": f.own, "shot": f.shot,
                        "quality": round(quality, 3), "reaction": round(reaction, 3), "source": f.source})
    return out


def _rank(cands: list[dict], section: str, mode: str, keep: int = 5) -> list[dict]:
    """Best first by the 11 §6 score, at most `keep`; the best own candidate always stays (mode fan)."""
    from worker.montage.fallback import score
    ranked = sorted(cands, key=lambda c: -score(c, section, mode))
    top = ranked[:keep]
    if mode == "fan" and not any(c["own"] for c in top):
        own = next((c for c in ranked if c["own"]), None)
        if own:
            top = top[:keep - 1] + [own]
    return top


def ana_input(seed: int = 0) -> tuple[dict, dict[str, str]]:
    """A 20-slot chorus segment (~39 s at 124 bpm) for Ana's personal clip: her two clips and a photo, three other
    fans, a pro video and two pro photos. Returns (director input, media -> participant)."""
    rng = random.Random(seed)
    frames = [
        Frame("c_ana1", uid("ana-clip-1"), "video", True, "crowd_singing", 0.62, "fan", 0, 11),
        Frame("c_ana2", uid("ana-clip-2"), "video", True, "crowd", 0.58, "fan", 8, 19),
        Frame("p_ana1", uid("ana-photo-1"), "photo", True, "crowd", 0.70, "fan", 4, 9),
        Frame("c_mihai", uid("mihai-clip"), "video", False, "stage_close", 0.85, "fan", 0, 19),
        Frame("c_ioana", uid("ioana-clip"), "video", False, "crowd_singing", 0.80, "fan", 2, 17),
        Frame("c_radu", uid("radu-clip"), "video", False, "stage_wide", 0.75, "fan", 6, 19),
        Frame("c_foto", uid("foto-clip"), "video", False, "stage_wide", 0.90, "pro", 0, 19),
        Frame("p_foto1", uid("foto-photo-1"), "photo", False, "stage_close", 0.88, "pro", 0, 19),
        Frame("p_foto2", uid("foto-photo-2"), "photo", False, "other", 0.80, "pro", 0, 19),
    ]
    owner = {uid("ana-clip-1"): "ana", uid("ana-clip-2"): "ana", uid("ana-photo-1"): "ana",
             uid("mihai-clip"): "mihai", uid("ioana-clip"): "ioana", uid("radu-clip"): "radu",
             uid("foto-clip"): "foto", uid("foto-photo-1"): "foto", uid("foto-photo-2"): "foto"}
    beats, bpm = 4, 124
    seconds = beats * 60 / bpm
    slots, candidates = [], {}
    for slot in range(20):
        section = "verse" if slot < 4 else "chorus"
        start = CHORUS_START_T + slot * seconds
        slots.append({"slot": slot, "section": section, "beats": beats,
                      "concert_t": [round(start, 3), round(start + seconds, 3)]})
        reaction = 0.55 + 0.4 * slot / 19
        candidates[str(slot)] = _rank(_candidates(frames, slot, rng, reaction), section, "fan")
    return ({"mode": "fan", "output": "personal_clip",
             "rules": {"own_share_min": 0.6, "max_uses_per_media": 3, "photo_share_max": 0.2},
             "audio": {"kind": "live", "song": "Ecou", "bpm": bpm}, "slots": slots, "candidates": candidates}, owner)


def tour_input(output: str = "aftermovie", participants: int = 14, slots: int = 24,
               seed: int = 0) -> tuple[dict, dict[str, str]]:
    """An aftermovie grid: two strong participants (a pro and a fan) are the best candidate nearly everywhere, so the
    director has to spread over the others to meet V4 and V5. One clip per participant, a frame per (clip, slot)."""
    rng = random.Random(seed)
    people = [f"p{i}" for i in range(participants)]
    sections = ["intro"] * 3 + ["verse"] * 5 + ["chorus"] * 6 + ["bridge"] * 3 + ["chorus"] * 5 + ["outro"] * 2
    sections = (sections * 2)[:slots]
    owner = {uid(f"clip-{p}"): p for p in people}
    candidates, slot_list = {}, []
    for slot in range(slots):
        rotating = [people[2 + (slot * 3 + k) % (participants - 2)] for k in range(3)]
        cands = []
        for p in ["p0", "p1", *rotating]:
            strong = p in ("p0", "p1")
            cands.append({"cand": f"{p}@{slot}", "media": uid(f"clip-{p}"), "type": "video", "own": False,
                          "shot": rng.choice(["stage_wide", "stage_close", "crowd", "crowd_singing"]),
                          "quality": round((0.95 if p == "p0" else 0.9 if p == "p1" else 0.6) + rng.uniform(0, 0.15)
                                           * (0 if strong else 1), 3),
                          "reaction": round(0.5 + 0.4 * rng.random(), 3), "source": "pro" if p == "p0" else "fan"})
        candidates[str(slot)] = _rank(cands, sections[slot], "tour")
        slot_list.append({"slot": slot, "section": sections[slot], "beats": 4})
    return ({"mode": "tour", "output": output,
             "rules": {"max_uses_per_media": 2, "photo_share_max": 0.3},
             "audio": {"kind": "soundtrack", "song": "Live 1", "bpm": 120}, "slots": slot_list,
             "candidates": candidates}, owner)


def mini_input(sections: list[str], cands: dict[int, list[dict]], *, mode: str = "tour", output: str = "teaser",
               own_share_min: float | None = None, max_uses: int = 3, photo_share: float = 0.2,
               beats: int = 4) -> dict:
    """A small hand-made input for one rule. Candidates are partial dicts; defaults fill the rest."""
    full = {}
    for slot, items in cands.items():
        full[str(slot)] = [{"type": "video", "own": False, "shot": None, "quality": 0.7, "reaction": 0.5,
                            "source": "fan", **c} for c in items]
    rules = {"max_uses_per_media": max_uses, "photo_share_max": photo_share}
    if own_share_min is not None:
        rules["own_share_min"] = own_share_min
    return {"mode": mode, "output": output, "rules": rules, "audio": {"kind": "live", "song": "T", "bpm": 120},
            "slots": [{"slot": i, "section": s, "beats": beats} for i, s in enumerate(sections)],
            "candidates": full}


def pick(director_input: dict, choices: dict[int, tuple[str, str]]) -> dict:
    """A director output: {slot: (cand, effect)}."""
    return {"assignments": [{"slot": s, "cand": c, "effect": e} for s, (c, e) in sorted(choices.items())]}

"""Candidates for every slot (11 §6): mandatory filters, score, top 5 per slot.

LLM-facing output carries ids only (11 §7.1: no names); `CandidateRef` keeps what the EDL needs (where in the media to
start) outside the director's input, because `director_input.schema.json` does not allow extra fields.
"""
from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass
from statistics import mean

from montage.segment import MIN_QUALITY, MIN_SYNC_VIDEO, REACTION_WINDOW_S
from montage.types import LIVE_OUTPUTS, STAGE_SHOTS, Media, ReactionBin, Slot

MIN_SYNC_PHOTO = 0.5
TOP_N = 5
SPREAD_PENALTY = 0.25  # per earlier first choice: larger than any quality gap worth keeping a clip on repeat
SHORT_SPREAD_PENALTY = 10.0  # the short aftermovie shows every file: an unused one always comes first
EPS = 0.05  # tolerance when checking that a clip covers a whole slot (frame rounding)
# pro photos may be unplaced only where the exact moment does not matter (11 §6)
PRO_UNPLACED_OUTPUTS = frozenset({"aftermovie", "carousel"})
SECTION_MATCH = {  # 1.0 / 0.8 / 0.6 by position; a shot not listed does not fit the section
    "intro": ("stage_wide", "crowd"),
    "verse": ("stage_close", "crowd", "stage_wide"),
    "chorus": ("crowd_singing", "crowd", "stage_wide"),
    "bridge": ("stage_close", "other", "crowd"),
    "outro": ("stage_wide", "crowd"),
}
MATCH_LEVELS = (1.0, 0.8, 0.6)
NO_SHOT_MATCH = 0.5  # shot_type is a P1 signal; without it every frame fits equally


@dataclass(frozen=True)
class CandidateRef:
    """Where a candidate comes from; the EDL builder (#27) turns it into `src_in_s`."""
    cand: str
    media_id: str
    slot: int
    src_in_s: float | None  # start inside the media (video); None for photos
    concert_t0: float | None


@dataclass(frozen=True)
class Gathered:
    candidates: dict[str, list[dict]]  # slot (as a string) -> candidates, best first (director_input shape)
    refs: dict[str, CandidateRef]  # cand id -> origin
    uncovered: list[int]  # slots nobody covers: the schema forbids empty lists, so they are left out


def section_match(section: str, shot: str | None) -> float:
    if shot is None:
        return NO_SHOT_MATCH
    fits = SECTION_MATCH.get(section)
    if fits is None:
        return NO_SHOT_MATCH
    return MATCH_LEVELS[fits.index(shot)] if shot in fits else 0.0


def is_own(m: Media, mode: str, fan_id: str | None) -> bool:
    return mode == "fan" and fan_id is not None and m.fan_id == fan_id


def is_soundtrack(output: str, variant: str = "default") -> bool:
    """Results on their own soundtrack (aftermovie, long teaser, carousel): the concert moment does not matter."""
    return output not in LIVE_OUTPUTS or (output == "teaser" and variant == "long")


def is_eligible(m: Media, *, mode: str, output: str, fan_id: str | None = None, variant: str = "default") -> bool:
    """The mandatory filters that do not depend on the slot."""
    if m.hidden:
        return False
    if not (m.consent_promo or is_own(m, mode, fan_id)):  # tour: consent only; fan: own, or others' with consent
        return False
    if is_soundtrack(output, variant):
        # the picture is laid on the soundtrack's beats and the clips are muted, so any processed clip or photo fits,
        # placed on a song of the concert or not (placement only feeds the statistics)
        return m.type in ("video", "photo") and m.status in ("placed", "unplaced")
    if m.type == "video":
        return m.status == "placed" and m.sync_confidence is not None and m.sync_confidence >= MIN_SYNC_VIDEO
    if m.type != "photo":
        return False
    if output == "personal_clip" and not is_own(m, mode, fan_id):
        return False  # photos in the personal clip are the fan's own only
    if m.status == "placed":
        return m.sync_confidence is not None and m.sync_confidence >= MIN_SYNC_PHOTO
    long_teaser = output == "teaser" and variant == "long"
    return m.status == "unplaced" and m.source == "pro" and (output in PRO_UNPLACED_OUTPUTS or long_teaser)


def _overlapping(m: Media, a: float, b: float):
    return [w for w in m.windows if w.quality is not None and w.concert_t0 is not None
            and w.concert_t0 < b and w.concert_t0 + (w.t1 - w.t0) > a]


def _shot(windows) -> str | None:
    shots = Counter(w.shot_type for w in windows if w.shot_type)
    return shots.most_common(1)[0][0] if shots else None


def _live_video(m: Media, slot: Slot):
    """(quality, shot, src_in_s, concert_t0): a clip must cover the WHOLE slot (multicam: image and sound same moment)."""
    if slot.concert_t is None or m.concert_offset_s is None or m.duration_s is None:
        return None
    a, b = slot.concert_t
    if m.concert_offset_s > a + EPS or m.concert_offset_s + m.duration_s < b - EPS:
        return None
    ws = _overlapping(m, a, b)
    if not ws:
        return None
    return mean(w.quality for w in ws), _shot(ws), a - m.concert_offset_s, a


def _live_photo(m: Media, slot: Slot):
    if slot.concert_t is None or m.status != "placed" or m.concert_offset_s is None or not m.windows:
        return None
    a, b = slot.concert_t
    if not (a <= m.concert_offset_s < b) or m.windows[0].quality is None:
        return None
    return m.windows[0].quality, m.windows[0].shot_type, None, m.concert_offset_s


def _soundtrack_video(m: Media, slot: Slot, used: list[tuple[float, float]] | None = None):
    """Any continuous stretch of a clip at least as long as the slot; the best-quality stretch not yet used wins."""
    if m.duration_s is None or m.duration_s < slot.duration_s - EPS:
        return None
    ws = sorted((w for w in m.windows if w.quality is not None), key=lambda w: w.t0)
    if not ws:
        return None
    step = max(1e-6, mean(w.t1 - w.t0 for w in ws))
    need = max(1, math.ceil(slot.duration_s / step - 1e-6))
    best = fresh = None
    for i in range(len(ws) - need + 1):
        chunk = ws[i:i + need]
        if chunk[-1].t1 - chunk[0].t0 < slot.duration_s - EPS:
            continue
        q = mean(w.quality for w in chunk)
        moment = None if m.concert_offset_s is None else m.concert_offset_s + chunk[0].t0
        hit = (q, _shot(chunk), chunk[0].t0, moment)
        if best is None or q > best[0]:
            best = hit
        overlaps = any(chunk[0].t0 < b and chunk[-1].t1 > a for a, b in used or ())
        if not overlaps and (fresh is None or q > fresh[0]):
            fresh = hit
    return fresh or best  # every stretch used already: repeat the best one


def _soundtrack_photo(m: Media, slot: Slot):
    if not m.windows or m.windows[0].quality is None:
        return None
    return m.windows[0].quality, m.windows[0].shot_type, None, m.concert_offset_s


def score(*, quality: float, reaction: float | None, section: str, shot: str | None, source: str, own: bool) -> float:
    s = 0.5 * quality + 0.3 * (reaction or 0.0) + 0.2 * section_match(section, shot)
    if source == "pro" and shot in STAGE_SHOTS:
        s += 0.10
    if own:
        s += 0.15
    return s


def gather_candidates(media: list[Media], slots: list[Slot], bins: list[ReactionBin], *, mode: str, output: str,
                      fan_id: str | None = None, variant: str = "default") -> Gathered:
    # the long teaser (P1) runs on the studio soundtrack like the aftermovie (11 §9)
    live = not is_soundtrack(output, variant)
    by_t = {b.t: b.reaction for b in bins}
    # soundtrack results are spread homogeneously: each slot prefers the media used least so far as a first choice,
    # and a reused clip contributes another stretch
    uses: Counter = Counter()
    stretches: dict[str, list[tuple[float, float]]] = {}

    def reaction_at(t: float | None) -> float | None:
        return None if t is None else by_t.get((t // REACTION_WINDOW_S) * REACTION_WINDOW_S)

    pool = [m for m in media if is_eligible(m, mode=mode, output=output, fan_id=fan_id, variant=variant)]
    candidates: dict[str, list[dict]] = {}
    refs: dict[str, CandidateRef] = {}
    uncovered: list[int] = []
    counter = 0
    for slot in slots:
        found = []
        for m in pool:
            probe = (_live_video if m.type == "video" else _live_photo) if live else \
                    (_soundtrack_video if m.type == "video" else _soundtrack_photo)
            hit = probe(m, slot, stretches.get(m.media_id)) if probe is _soundtrack_video else probe(m, slot)
            if hit is None or hit[0] < MIN_QUALITY:
                continue
            quality, shot, src_in, moment = hit
            mid = moment if moment is not None else (slot.concert_t[0] + slot.duration_s / 2 if slot.concert_t else None)
            reaction = reaction_at(mid)
            own = is_own(m, mode, fan_id)
            found.append((score(quality=quality, reaction=reaction, section=slot.section, shot=shot, source=m.source,
                                own=own), m, quality, shot, reaction, own, src_in, moment))
        if not live:
            spread = SHORT_SPREAD_PENALTY if (output, variant) == ("aftermovie", "short") else SPREAD_PENALTY
            found = [(f[0] - spread * uses[f[1].media_id], *f[1:]) for f in found]
        found.sort(key=lambda f: (-f[0], f[1].media_id))
        if not found:
            uncovered.append(slot.slot)
            continue
        if not live:
            first = found[0]
            uses[first[1].media_id] += 1
            if first[1].type == "video" and first[6] is not None:
                stretches.setdefault(first[1].media_id, []).append((first[6], first[6] + slot.duration_s))
        out = []
        for _, m, quality, shot, reaction, own, src_in, moment in found[:TOP_N]:
            counter += 1
            cand = f"c{counter}"
            item = {"cand": cand, "media": m.media_id, "type": m.type, "own": own, "shot": shot,
                    "quality": round(quality, 3), "reaction": None if reaction is None else round(reaction, 3),
                    "source": m.source}
            out.append(item)
            refs[cand] = CandidateRef(cand, m.media_id, slot.slot, src_in, moment)
        candidates[str(slot.slot)] = out
    return Gathered(candidates=candidates, refs=refs, uncovered=uncovered)

"""The rule-based director (11 §8): always produces a montage, with or without the LLM.

Viterbi over the slots maximises the sum of candidate scores, with a penalty for the same media in neighbouring
slots (-0.3, unless it is the continuation of the same shot) and for the same shot type (-0.1). A greedy repair
then replaces the lowest-scoring choices until V3-V6 hold. Deterministic: ties go to the candidate that comes first
in the slot's list (best first), so the same input always gives the same answer.
"""
from __future__ import annotations

from typing import Mapping

from montage.validate import Report, allowed_effects, covered_slots, shots_of, validate

SAME_MEDIA_PENALTY = 0.3
SAME_SHOT_PENALTY = 0.1
PRO_STAGE_BONUS = 0.10  # 11 §6: pro footage on stage shots
OWN_BONUS = 0.15  # 11 §6: the fan's own media, mode fan
STAGE_SHOTS = ("stage_wide", "stage_close")
NO_SHOT_MATCH = 0.5  # 11 §6: without shot_type the match is 0.5 for every frame
# 11 §6: best-fitting shot types for a section, matching 1.0 / 0.8 / 0.6; any other type matches 0
SECTION_MATCH: dict[str, tuple[str, ...]] = {
    "intro": ("stage_wide", "crowd"),
    "verse": ("stage_close", "crowd", "stage_wide"),
    "chorus": ("crowd_singing", "crowd", "stage_wide"),
    "bridge": ("stage_close", "other", "crowd"),
    "outro": ("stage_wide", "crowd"),
}
MATCH_VALUES = (1.0, 0.8, 0.6)
MAX_REPAIR_STEPS_PER_SLOT = 4


def section_match(section: str, shot: str | None) -> float:
    if shot is None:
        return NO_SHOT_MATCH
    order = SECTION_MATCH.get(section, ())
    return MATCH_VALUES[order.index(shot)] if shot in order else 0.0


def score(cand: dict, section: str, mode: str) -> float:
    """11 §6: 0.5 quality + 0.3 reaction at that moment + 0.2 section match, plus the bonuses."""
    value = 0.5 * cand["quality"] + 0.3 * (cand.get("reaction") or 0.0) + 0.2 * section_match(section, cand.get("shot"))
    if cand["source"] == "pro" and cand.get("shot") in STAGE_SHOTS:
        value += PRO_STAGE_BONUS
    if mode == "fan" and cand["own"]:
        value += OWN_BONUS
    return value


def _transition(prev: dict, cur: dict) -> float:
    if prev["cand"] == cur["cand"]:  # the same frame continues: one longer shot, no penalty
        return 0.0
    penalty = 0.0
    if prev["media"] == cur["media"]:
        penalty -= SAME_MEDIA_PENALTY
    if cur.get("shot") is not None and prev.get("shot") == cur.get("shot"):
        penalty -= SAME_SHOT_PENALTY
    return penalty


def _effect(cand: dict) -> str:
    return "none" if cand["type"] == "video" else "ken_burns"


class _Plan:
    """The slots in order, their candidate lists and the current choice (an index into each list)."""

    def __init__(self, director_input: dict):
        self.input = director_input
        self.mode = director_input["mode"]
        by_slot = director_input["candidates"]
        self.slots = covered_slots(director_input)
        self.section = {s["slot"]: s["section"] for s in director_input["slots"]}
        self.cands = {slot: by_slot[str(slot)] for slot in self.slots}
        self.base = {slot: [score(c, self.section[slot], self.mode) for c in self.cands[slot]] for slot in self.slots}
        self.choice: dict[int, int] = {}
        self.effects: dict[int, str] = {}  # the model's effects, kept while its choice in that slot stands

    def output(self) -> dict:
        out = []
        for s in self.slots:
            cand = self.cands[s][self.choice[s]]
            effect = self.effects.get(s)
            if effect not in allowed_effects(cand["type"], self.section[s]):
                effect = _effect(cand)
            out.append({"slot": s, "cand": cand["cand"], "effect": effect})
        return {"assignments": out}

    def current(self, slot: int) -> dict:
        return self.cands[slot][self.choice[slot]]

    def shot_counts(self) -> dict[str, int]:
        """Distinct shots per media under the current choice (V4)."""
        chosen = {s: ({"effect": _effect(self.current(s))}, self.current(s)) for s in self.slots}
        counts: dict[str, int] = {}
        for shot in shots_of(self.input, chosen):
            counts[shot.media] = counts.get(shot.media, 0) + 1
        return counts


def _viterbi(plan: _Plan) -> None:
    best: list[list[float]] = []
    back: list[list[int]] = []
    for i, slot in enumerate(plan.slots):
        row, link = [], []
        for j, cand in enumerate(plan.cands[slot]):
            if i == 0:
                row.append(plan.base[slot][j])
                link.append(-1)
                continue
            prev_slot = plan.slots[i - 1]
            top, top_k = None, 0
            for k, prev in enumerate(plan.cands[prev_slot]):
                # a gap in the slot numbers breaks continuity: no penalty and no continuation
                contiguous = prev_slot == slot - 1
                value = best[i - 1][k] + (_transition(prev, cand) if contiguous else 0.0)
                if top is None or value > top:  # strict: ties keep the earlier (better-ranked) candidate
                    top, top_k = value, k
            row.append(plan.base[slot][j] + top)
            link.append(top_k)
        best.append(row)
        back.append(link)
    j = max(range(len(best[-1])), key=lambda x: (best[-1][x], -x))
    for i in range(len(plan.slots) - 1, -1, -1):
        plan.choice[plan.slots[i]] = j
        j = back[i][j]


def _blocking(plan: _Plan, participants: Mapping[str, str] | None) -> Report:
    return validate(plan.input, plan.output(), participants=participants)


def _swap(plan: _Plan, slot: int, new: int) -> bool:
    if new == plan.choice[slot]:
        return False
    plan.choice[slot] = new
    plan.effects.pop(slot, None)
    return True


CONTINUATION_BONUS = 1.0  # repairs prefer extending a neighbouring shot: it adds no new shot and no new cut


def _continues(plan: _Plan, slot: int, cand: dict) -> bool:
    """True if the same frame is already chosen in a neighbouring slot (the slots merge into one shot)."""
    return any(n in plan.choice and plan.current(n)["cand"] == cand["cand"] for n in (slot - 1, slot + 1))


def _photo_share(plan: _Plan) -> float:
    beats = {sl["slot"]: sl["beats"] for sl in plan.input["slots"]}
    return sum(beats[s] for s in plan.slots if plan.current(s)["type"] == "photo") / sum(beats.values())


def _fits(plan: _Plan, slot: int, j: int) -> bool:
    """Would choosing candidate j in this slot keep V4 and V6 from getting worse? Simulated: filling a gap between two
    shots of the same frame merges them, so it can lower a count; adding a new shot to a full media cannot."""
    limit, max_photo = plan.input["rules"]["max_uses_per_media"], plan.input["rules"]["photo_share_max"]
    old = plan.choice[slot]
    media = plan.cands[slot][j]["media"]
    before_count, before_photo = plan.shot_counts().get(media, 0), _photo_share(plan)
    plan.choice[slot] = j
    try:
        after_count, after_photo = plan.shot_counts().get(media, 0), _photo_share(plan)
    finally:
        plan.choice[slot] = old
    return ((after_count <= limit or after_count <= before_count)
            and (after_photo <= max_photo + 1e-9 or after_photo <= before_photo + 1e-9))


def _best(plan: _Plan, slot: int, ok) -> int | None:
    """Index of the best candidate in a slot that satisfies `ok` and fits the V4 and V6 limits. Scores decide, with a
    bonus for continuing a neighbouring shot (it adds no cut); ties go to the earlier candidate."""
    pool = [j for j, c in enumerate(plan.cands[slot]) if ok(c)]
    pool.sort(key=lambda j: (-(plan.base[slot][j] + (CONTINUATION_BONUS if _continues(plan, slot, plan.cands[slot][j])
                                                      else 0.0)), j))
    return next((j for j in pool if _fits(plan, slot, j)), None)


def _repair_v3(plan: _Plan) -> bool:
    """More of the fan's own media: in the lowest-scoring slot that has one, switch to the best own candidate."""
    def extends(s: int) -> bool:
        new = _best(plan, s, lambda c: c["own"])
        return new is not None and _continues(plan, s, plan.cands[s][new])

    for slot in sorted((s for s in plan.slots if not plan.current(s)["own"]),
                       key=lambda s: (not extends(s), plan.base[s][plan.choice[s]], s)):
        new = _best(plan, slot, lambda c: c["own"])
        if new is not None and _swap(plan, slot, new):
            return True
    return False


def _repair_v4(plan: _Plan, media: str) -> bool:
    """A media is in too many shots: drop its lowest-scoring shot for the best candidates of other media."""
    chosen = {s: ({"effect": _effect(plan.current(s))}, plan.current(s)) for s in plan.slots}
    shots = [sh for sh in shots_of(plan.input, chosen) if sh.media == media]
    shots.sort(key=lambda sh: (sum(plan.base[s][plan.choice[s]] for s in sh.slots) / len(sh.slots), sh.slots[0]))
    for shot in shots:
        changed = False
        for slot in shot.slots:
            new = _best(plan, slot, lambda c: c["media"] != media)
            changed |= new is not None and _swap(plan, slot, new)
        if changed:
            return True
    return False


def _repair_v5(plan: _Plan, participants: Mapping[str, str]) -> bool:
    """Too few participants: in the lowest-scoring slot, switch to a participant not used yet."""
    used = [participants.get(plan.current(s)["media"]) for s in plan.slots]
    counts = {p: used.count(p) for p in set(used)}
    for slot in sorted(plan.slots, key=lambda s: (plan.base[s][plan.choice[s]], s)):
        if counts.get(participants.get(plan.current(slot)["media"]), 0) < 2:
            continue  # taking this slot away would lose a participant
        new = _best(plan, slot, lambda c: c["media"] in participants and participants[c["media"]] not in counts)
        if new is not None and _swap(plan, slot, new):
            return True
    return False


def _repair_v6(plan: _Plan) -> bool:
    """Too many photos: the lowest-scoring photo slot takes its best video."""
    for slot in sorted((s for s in plan.slots if plan.current(s)["type"] == "photo"),
                       key=lambda s: (plan.base[s][plan.choice[s]], s)):
        new = _best(plan, slot, lambda c: c["type"] == "video")
        if new is not None and _swap(plan, slot, new):
            return True
    return False


def _repair(plan: _Plan, participants: Mapping[str, str] | None) -> None:
    for _ in range(MAX_REPAIR_STEPS_PER_SLOT * len(plan.slots) + 20):
        report = _blocking(plan, participants)
        fixed = False
        for rule in ("V3", "V4", "V5", "V6"):
            violations = [v for v in report.blocking if v.rule == rule]
            if not violations:
                continue
            if rule == "V3":
                fixed = _repair_v3(plan)
            elif rule == "V4":
                fixed = any(_repair_v4(plan, v.media) for v in violations)
            elif rule == "V5" and participants is not None:
                fixed = _repair_v5(plan, participants)
            elif rule == "V6":
                fixed = _repair_v6(plan)
            if fixed:
                break
        if not fixed:
            break


def rule_based(director_input: dict, *, participants: Mapping[str, str] | None = None) -> tuple[dict, Report]:
    """The director's output (same shape as the LLM's) and its validation report. If a rule cannot be met with the
    candidates given, the report says so: the montage is still made, the tour manager sees the reason."""
    plan = _Plan(director_input)
    _viterbi(plan)
    _repair(plan, participants)
    out = plan.output()
    out["notes"] = "Montaj pe reguli (fără model): cele mai bune cadre pe slot, fără repetări vecine."
    return out, validate(director_input, out, participants=participants)


def repair_answer(director_input: dict, answer: dict, *, participants: Mapping[str, str] | None = None) -> dict:
    """The model's answer with its bookkeeping mistakes fixed, its creative choices kept: a candidate taken from
    another slot becomes the same media's candidate in this slot (else the slot's best), a missing slot gets its best
    candidate, a forbidden effect the default one; then the same V3-V6 repairs as the rule-based variant."""
    plan = _Plan(director_input)
    by_media = {s: {c["media"]: j for j, c in reversed(list(enumerate(plan.cands[s])))} for s in plan.slots}
    by_cand = {c["cand"]: c for s in plan.slots for c in plan.cands[s]}
    given: dict[int, dict] = {}
    for a in answer.get("assignments") or []:
        if isinstance(a, dict) and a.get("slot") in plan.cands and a["slot"] not in given:
            given[a["slot"]] = a
    for s in plan.slots:
        a = given.get(s)
        j = None
        if a is not None:
            j = next((k for k, c in enumerate(plan.cands[s]) if c["cand"] == a.get("cand")), None)
            if j is None and a.get("cand") in by_cand:
                j = by_media[s].get(by_cand[a["cand"]]["media"])
        if j is None:
            j = max(range(len(plan.cands[s])), key=lambda k: (plan.base[s][k], -k))
        else:
            plan.effects[s] = a.get("effect")
        plan.choice[s] = j
    _repair(plan, participants)
    out = plan.output()
    if answer.get("notes"):
        out["notes"] = answer["notes"]
    return out

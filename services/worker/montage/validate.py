"""The director's answer against rules V1-V7 (11 §7.4). Pure: works on the director input and output JSON.

Readings of 11 §7.4 that the text leaves open (also listed in the PR):
- duration = slot beats: every slot is a whole number of beats, and the beats are what the grid is built from;
- a "shot" is a run of consecutive slots with the same `cand` (11 §5.5: same frame = one shot), so the same media
  used again later, or through another `cand`, is a new shot (V4);
- V3 "the fan's usable frames": every own *media* that appears in the candidate lists;
- a slot with no candidates (`candidates` has no entry for it, 11 §4 `uncovered_slots` of the graph) is not asked of the
  model and is no violation: nobody can be chosen there. It is listed in `Report.uncovered_slots`; shares (V3, V6) are
  computed over the slots that have candidates;
- V5 needs to know who filmed what, which `director_input` does not carry (ids only): the caller passes
  `participants` (media -> participant); without it V5 is reported as skipped, never silently passed.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping

CHORUS = "chorus"
VIDEO_EFFECTS = frozenset({"none", "zoom_in", "zoom_out"})
PHOTO_EFFECTS = frozenset({"ken_burns"})
CHORUS_VIDEO_EFFECTS = frozenset({"flash"})  # on the downbeat of a chorus; every slot starts on a downbeat
CHORUS_PHOTO_EFFECTS = frozenset({"photo_dump"})
MAX_SAME_SHOT_RUN = 3  # V7
AFTERMOVIE_PARTICIPANTS = 8  # V5
REEL_PARTICIPANTS = 2  # V5

BLOCKING_RULES = ("V1", "V2", "V3", "V4", "V5", "V6")
WARNING_RULES = ("V7",)


@dataclass(frozen=True)
class Violation:
    rule: str
    message: str
    slot: int | None = None
    media: str | None = None

    @property
    def blocking(self) -> bool:
        return self.rule in BLOCKING_RULES

    @property
    def severity(self) -> str:
        return "blocking" if self.blocking else "warning"

    def text(self) -> str:
        """One line for the model's feedback."""
        where = f" (slotul {self.slot})" if self.slot is not None else ""
        return f"{self.rule}{where}: {self.message}"

    def to_json(self) -> dict:
        return {"rule": self.rule, "severity": self.severity, "slot": self.slot, "media": self.media,
                "message": self.message}


@dataclass
class Report:
    violations: list[Violation] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)  # rules that could not be evaluated, with the reason
    uncovered_slots: list[int] = field(default_factory=list)  # no candidate at all: left as gaps in the EDL

    @property
    def blocking(self) -> list[Violation]:
        return [v for v in self.violations if v.blocking]

    @property
    def warnings(self) -> list[Violation]:
        return [v for v in self.violations if not v.blocking]

    @property
    def ok(self) -> bool:
        return not self.blocking

    def errors(self) -> list[str]:
        """Blocking violations as text: what goes back to the model on the retry."""
        return [v.text() for v in self.blocking]

    def to_json(self) -> dict:
        """Stored in `edl.validation`."""
        return {"ok": self.ok, "blocking": [v.to_json() for v in self.blocking],
                "warnings": [v.to_json() for v in self.warnings], "skipped": list(self.skipped),
                "uncovered_slots": list(self.uncovered_slots)}


@dataclass(frozen=True)
class Shot:
    """Consecutive slots with the same candidate: one shot (11 §5.5)."""
    slots: tuple[int, ...]
    cand: dict
    section: str
    beats: int
    effect: str

    @property
    def media(self) -> str:
        return self.cand["media"]


def allowed_effects(cand_type: str, section: str) -> frozenset[str]:
    if cand_type == "video":
        return VIDEO_EFFECTS | (CHORUS_VIDEO_EFFECTS if section == CHORUS else frozenset())
    return PHOTO_EFFECTS | (CHORUS_PHOTO_EFFECTS if section == CHORUS else frozenset())


def candidates_by_slot(director_input: dict) -> dict[int, dict[str, dict]]:
    return {int(slot): {c["cand"]: c for c in cands} for slot, cands in director_input["candidates"].items()}


def covered_slots(director_input: dict) -> list[int]:
    """The slots that have at least one candidate, in order."""
    have = {int(slot) for slot, cands in director_input["candidates"].items() if cands}
    return sorted(s["slot"] for s in director_input["slots"] if s["slot"] in have)


def uncovered_slots(director_input: dict) -> list[int]:
    covered = set(covered_slots(director_input))
    return sorted(s["slot"] for s in director_input["slots"] if s["slot"] not in covered)


def resolve(director_input: dict, output: dict) -> tuple[dict[int, tuple[dict, dict]], list[Violation]]:
    """V1: exactly one existing candidate for each slot. Returns {slot: (assignment, candidate)} for the slots
    that resolve, plus the V1 violations; the other rules only look at what resolves."""
    by_slot = candidates_by_slot(director_input)
    slots = set(covered_slots(director_input))
    violations: list[Violation] = []
    seen: dict[int, list[dict]] = {}
    for a in output.get("assignments", []):
        seen.setdefault(a["slot"], []).append(a)
    chosen: dict[int, tuple[dict, dict]] = {}
    for slot in sorted(slots):
        got = seen.get(slot, [])
        if not got:
            violations.append(Violation("V1", "slotul nu are niciun candidat ales", slot=slot))
            continue
        if len(got) > 1:
            violations.append(Violation("V1", f"slotul are {len(got)} alegeri; trebuie exact una", slot=slot))
            continue
        cand = by_slot.get(slot, {}).get(got[0]["cand"])
        if cand is None:
            violations.append(Violation("V1", f"candidatul „{got[0]['cand']}” nu e în lista slotului", slot=slot))
            continue
        chosen[slot] = (got[0], cand)
    for slot in sorted(set(seen) - slots):
        violations.append(Violation("V1", "slot inexistent în grilă sau fără candidați", slot=slot))
    return chosen, violations


def shots_of(director_input: dict, chosen: Mapping[int, tuple[dict, dict]]) -> list[Shot]:
    """Runs of consecutive slots with the same candidate; a missing slot breaks a run."""
    meta = {s["slot"]: s for s in director_input["slots"]}
    shots: list[Shot] = []
    for slot in sorted(chosen):
        assignment, cand = chosen[slot]
        last = shots[-1] if shots else None
        if last and last.slots[-1] == slot - 1 and last.cand["cand"] == cand["cand"]:
            shots[-1] = Shot(last.slots + (slot,), last.cand, last.section, last.beats + meta[slot]["beats"],
                             last.effect)
        else:
            shots.append(Shot((slot,), cand, meta[slot]["section"], meta[slot]["beats"], assignment["effect"]))
    return shots


def _beats(director_input: dict) -> dict[int, int]:
    """Beats of the slots that have candidates: the montage's duration for V3 and V6."""
    covered = set(covered_slots(director_input))
    return {s["slot"]: s["beats"] for s in director_input["slots"] if s["slot"] in covered}


def validate(director_input: dict, output: dict, *, participants: Mapping[str, str] | None = None) -> Report:
    """V1-V7 on the director's output. `participants` maps media -> participant, for V5."""
    rules = director_input["rules"]
    report = Report(uncovered_slots=uncovered_slots(director_input))
    chosen, v1 = resolve(director_input, output)
    report.violations += v1
    by_slot = candidates_by_slot(director_input)
    beats = _beats(director_input)
    sections = {s["slot"]: s["section"] for s in director_input["slots"]}
    total_beats = sum(beats.values())

    # V2: the effect is allowed for the media type and the section
    for slot, (assignment, cand) in sorted(chosen.items()):
        if assignment["effect"] not in allowed_effects(cand["type"], sections[slot]):
            report.violations.append(Violation(
                "V2", f"efectul „{assignment['effect']}” nu e permis pentru {cand['type']} în secțiunea "
                      f"„{sections[slot]}”", slot=slot, media=cand["media"]))

    # V3: mode fan, the fan's own media cover enough of the duration, or all their usable media are used
    own_min = rules.get("own_share_min")
    if director_input["mode"] == "fan" and own_min is not None and total_beats:
        own_beats = sum(beats[s] for s, (_, c) in chosen.items() if c["own"])
        own_media = {c["media"] for cands in director_input["candidates"].values() for c in cands if c["own"]}
        used = {c["media"] for _, c in chosen.values()}
        share = own_beats / total_beats
        if own_media and share + 1e-9 < own_min and not own_media <= used:
            missed = sorted(s for s, (_, c) in chosen.items() if not c["own"]
                            and any(x["own"] for x in by_slot[s].values()))
            report.violations.append(Violation(
                "V3", f"materialele fanului acoperă {share:.0%} din durată (minimum {own_min:.0%}) și nu toate "
                      f"cadrele lui utilizabile au intrat; sloturi cu material propriu neales: "
                      f"{', '.join(map(str, missed[:8]))}", slot=missed[0] if missed else None))

    shots = shots_of(director_input, chosen)

    # V4: a media in at most `max_uses_per_media` distinct shots
    limit = rules["max_uses_per_media"]
    per_media: dict[str, list[Shot]] = {}
    for shot in shots:
        per_media.setdefault(shot.media, []).append(shot)
    for media, used_in in sorted(per_media.items()):
        if len(used_in) > limit:
            report.violations.append(Violation(
                "V4", f"materialul apare în {len(used_in)} cadre diferite (maximum {limit})",
                slot=used_in[limit].slots[0], media=media))

    # V5: aftermovie and reels draw on enough distinct participants
    out_kind = director_input["output"]
    if out_kind in ("aftermovie", "reel"):
        if participants is None:
            report.skipped.append("V5: lipsește maparea material -> participant")
        else:
            everyone = {participants[c["media"]] for cands in director_input["candidates"].values()
                        for c in cands if c["media"] in participants}
            used_p = {participants[c["media"]] for _, c in chosen.values() if c["media"] in participants}
            need = min(AFTERMOVIE_PARTICIPANTS if out_kind == "aftermovie" else REEL_PARTICIPANTS, len(everyone))
            if len(used_p) < need:
                spare = next((s for s in sorted(by_slot) for c in by_slot[s].values()
                              if c["media"] in participants and participants[c["media"]] not in used_p), None)
                report.violations.append(Violation(
                    "V5", f"cadrele vin de la {len(used_p)} participanți distincți; minimum {need}", slot=spare))

    # V6: photos are at most `photo_share_max` of the duration
    photo_beats = sum(beats[s] for s, (_, c) in chosen.items() if c["type"] == "photo")
    if total_beats and photo_beats / total_beats > rules["photo_share_max"] + 1e-9:
        first = min(s for s, (_, c) in chosen.items() if c["type"] == "photo")
        report.violations.append(Violation(
            "V6", f"pozele ocupă {photo_beats / total_beats:.0%} din durată (maximum "
                  f"{rules['photo_share_max']:.0%})", slot=first))

    # V7 (warning): the same shot type in more than 3 consecutive slots
    run_type, run_len = None, 0
    for slot in sorted(chosen):
        shot_type = chosen[slot][1].get("shot")
        run_len = run_len + 1 if shot_type is not None and shot_type == run_type else 1
        run_type = shot_type
        if shot_type is not None and run_len == MAX_SAME_SHOT_RUN + 1:
            report.violations.append(Violation(
                "V7", f"același tip de cadru („{shot_type}”) în mai mult de {MAX_SAME_SHOT_RUN} sloturi la rând",
                slot=slot))
    return report

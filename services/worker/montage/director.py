"""The montage director (11 §7): the LLM picks one candidate per slot, code validates it, and the rule-based
variant answers when the model cannot (11 §4: director -> validate -> one retry with the errors -> fallback).

The model never sees video: it gets the compact director input (ids only) and answers after director_output.schema.json.
"""
from __future__ import annotations

import json
import logging
import math
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping

from llm import LLMClient, retry_then_fallback, schema_errors

from montage.fallback import repair_answer, rule_based
from montage.validate import Report, covered_slots, validate

PROMPT_VERSION = "director_v2"
PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"
OUTPUT_DESCRIPTION = {
    "personal_clip": "clipul personal al unui fan, în care ale lui trebuie să conducă",
    "aftermovie": "aftermovie-ul serii, cu cadre din cât mai multe piese și de la cât mai mulți oameni",
    "reel": "un reel scurt pe un refren",
    "teaser": "teaserul pentru orașul următor, cu momentul serii din mai multe unghiuri",
}


def _contracts_dir() -> Path:
    if os.environ.get("CONTRACTS_DIR"):
        return Path(os.environ["CONTRACTS_DIR"])
    return Path(__file__).resolve().parents[3] / "contracts"


def load_schema(name: str) -> dict:
    """`director_input`, `director_output` or `edl`."""
    return json.loads((_contracts_dir() / "json" / f"{name}.schema.json").read_text(encoding="utf-8"))


log = logging.getLogger(__name__)


@dataclass
class DirectorResult:
    output: dict  # the chosen assignments, director_output.schema.json
    report: Report  # V1-V7 on that output (stored in edl.validation)
    fallback_used: bool
    attempts: int  # calls to the model
    prompt_version: str = PROMPT_VERSION
    model: str | None = None  # None when the rule-based variant answered
    errors: list[list[str]] = field(default_factory=list)  # what was wrong with each rejected attempt
    repaired: list[str] = field(default_factory=list)  # the model's mistakes fixed in code instead of a new call


def budget(director_input: dict) -> dict:
    """The rules as numbers the model can count against: beats in total, at most N beats of photos, etc."""
    rules = director_input["rules"]
    total = sum(s["beats"] for s in director_input["slots"])
    return {"slots": len(director_input["slots"]), "total_beats": total,
            "photo_beats_max": int(total * rules["photo_share_max"]),
            "own_beats_min": math.ceil(total * rules.get("own_share_min", 0)),
            "max_uses_per_media": rules["max_uses_per_media"]}


def build_prompt(director_input: dict, errors: list[str] | None = None) -> str:
    template = (PROMPTS_DIR / f"{PROMPT_VERSION}.md").read_text(encoding="utf-8")
    b = budget(director_input)
    prompt = template.replace("{output_description}", OUTPUT_DESCRIPTION[director_input["output"]])
    for k, v in b.items():
        prompt = prompt.replace("{" + k + "}", str(v))
    prompt = prompt.replace("{input_json}", json.dumps(director_input, ensure_ascii=False, separators=(",", ":")))
    if errors:
        prompt += ("\n\nRăspunsul anterior a fost respins de verificare. Corectează:\n"
                   + "\n".join(f"- {e}" for e in errors))
    return prompt


def _sorted(answer: dict) -> dict:
    """The slots in order, whatever order the model used."""
    if isinstance(answer, dict) and isinstance(answer.get("assignments"), list):
        return {**answer, "assignments": sorted(answer["assignments"], key=lambda a: a["slot"])}
    return answer


def direct(director_input: dict, llm: LLMClient | None, *, rules: Mapping | None = None,
           participants: Mapping[str, str] | None = None, max_attempts: int = 2) -> DirectorResult:
    """Chooses the shots. `rules` overrides `director_input["rules"]` key by key; `participants` (media ->
    participant) lets V5 and its repair run (aftermovie, reels). Without a model the rule-based variant answers."""
    inp = {**director_input, "rules": {**director_input["rules"], **(rules or {})}}
    bad = schema_errors(inp, load_schema("director_input"))
    if bad:
        raise ValueError("director input invalid: " + "; ".join(bad[:5]))
    covered = covered_slots(inp)
    if not covered:
        raise ValueError("no slot has candidates: there is nothing to direct")
    # slots nobody covers are not asked of the model; they stay gaps in the EDL (see validate.py)
    askable = {**inp, "slots": [s for s in inp["slots"] if s["slot"] in set(covered)]}

    def fallback() -> dict:
        return rule_based(inp, participants=participants)[0]

    if llm is None:
        out = fallback()
        return DirectorResult(out, validate(inp, out, participants=participants), True, 0)

    schema = load_schema("director_output")
    repaired: list[str] = []

    def ask(feedback: list[str] | None) -> dict:
        answer = _sorted(llm.complete_json(build_prompt(askable, feedback), schema, prompt_version=PROMPT_VERSION))
        raw = validate(inp, answer, participants=participants).errors()
        if not raw:
            return answer
        # bookkeeping mistakes (a candidate of another slot, too many photo beats) are fixed in code: the model's
        # picks stay, and no second 30 s call is needed; what the repair cannot fix still goes to retry/fallback
        fixed = repair_answer(inp, answer, participants=participants)
        repaired[:] = raw
        log.info("director_llm_repaired %s", json.dumps({"errors": raw[:10], "n": len(raw)}, ensure_ascii=False))
        return fixed

    def check(answer: dict) -> list[str]:
        return validate(inp, answer, participants=participants).errors()

    outcome = retry_then_fallback(ask, check, fallback, retries=max_attempts - 1, event="director_llm")
    return DirectorResult(
        output=outcome.value, report=validate(inp, outcome.value, participants=participants),
        fallback_used=not outcome.from_llm, attempts=outcome.attempts,
        model=(getattr(llm, "model", None) or type(llm).__name__) if outcome.from_llm else None,
        errors=outcome.errors, repaired=list(repaired) if outcome.from_llm else [])

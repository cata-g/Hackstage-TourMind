"""The report summary for the label (20 §6, #33): written by the LLM from the report JSON only, checked by code.

Every number in the text must exist in the JSON (`check_numbers`), at most 120 words, at most one recommendation.
A rejected text gets one retry with the errors (the wrong numbers listed); then the fixed template. With no LLM
(unavailable, or no credentials) the template comes straight away. `show_reports.model` says which one it was.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from llm import LLMClient, check_numbers, retry_then_fallback

from reports.template import template_summary

PROMPT_VERSION = "summary_v1"
PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"
MAX_WORDS = 120
RECOMMENDATION = "Recomandare"
TEMPLATE = "template"

# the model's answer; the summary itself is not part of the report JSON (show_reports.summary_text)
SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["summary"],
    "properties": {"summary": {"type": "string", "minLength": 1, "maxLength": 1500}},
}


def facts(report: dict) -> dict:
    """What the model sees and what its numbers are checked against: the report without the concert's id
    (the digits of a UUID would pass as allowed numbers)."""
    return {**report, "concert": {k: v for k, v in report["concert"].items() if k != "id"}}


def build_prompt(report: dict, errors: list[str] | None = None) -> str:
    data = facts(report)
    concert = data["concert"]
    label_rule = ("Datele sunt demonstrative (`data_label = demonstrativ`): spui asta o dată, la început."
                  if concert["data_label"] == "demonstrativ" else "Datele sunt reale.")
    ranking_rule = ("`top` și `weakest` sunt goale: spui că datele nu ajung pentru o comparație între piese și nu "
                    "numești piese mai bune sau mai slabe." if not data["top"] else
                    "Numești piesele din `top` și `weakest` exact cum apar.")
    prompt = (PROMPTS_DIR / f"{PROMPT_VERSION}.md").read_text(encoding="utf-8").format(
        venue=concert["venue"], city=concert["city"], date=concert["date"], label_rule=label_rule,
        ranking_rule=ranking_rule, data_json=json.dumps(data, ensure_ascii=False, indent=1))
    if errors:
        prompt += "\n\nRezumatul anterior a fost respins de verificare. Corectează:\n" + "\n".join(f"- {e}" for e in errors)
    return prompt


def check_summary(text: str, report: dict) -> list[str]:
    errors = []
    bad = check_numbers(text, facts(report))
    if bad:
        errors.append(f"Numere care nu există în JSON: {', '.join(bad)}. Folosește doar numerele din JSON.")
    words = len(text.split())
    if words > MAX_WORDS:
        errors.append(f"Rezumatul are {words} de cuvinte; limita e {MAX_WORDS}.")
    if text.count(RECOMMENDATION) > 1:
        errors.append("Scrie o singură recomandare.")
    return errors


@dataclass
class Summary:
    text: str
    model: str  # the model id, or "template"
    attempts: int = 0
    errors: list[list[str]] = field(default_factory=list)


def model_name(llm: LLMClient) -> str:
    inner = getattr(llm, "inner", None)  # RecordingLLM in demo mode wraps the real client
    return getattr(llm, "model", None) or getattr(inner, "model", None) or type(llm).__name__


def summarize(report: dict, llm: LLMClient | None) -> Summary:
    if llm is None:
        return Summary(template_summary(report), TEMPLATE)

    def ask(feedback: list[str] | None) -> str:
        answer = llm.complete_json(build_prompt(report, feedback), SCHEMA, prompt_version=PROMPT_VERSION)
        return answer["summary"].strip()

    outcome = retry_then_fallback(ask, lambda text: check_summary(text, report), lambda: template_summary(report),
                                  retries=1, event="report_summary")
    return Summary(outcome.value, model_name(llm) if outcome.from_llm else TEMPLATE, outcome.attempts,
                   outcome.errors)


def summarizer(llm: LLMClient | None):
    """`summarize` argument of `reports.generate.generate`."""
    def run(report: dict) -> tuple[str, str]:
        result = summarize(report, llm)
        return result.text, result.model
    return run

"""`retry_then_fallback` (00 §6.4, 20 §6): one retry with the errors as feedback, then the rule-based variant."""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from typing import Any, Callable

from .errors import LLMInvalid, LLMUnavailable

log = logging.getLogger("llm")


@dataclass
class Outcome:
    value: Any
    source: str  # "llm" | "fallback"
    attempts: int  # calls to the model
    errors: list[list[str]] = field(default_factory=list)  # per failed attempt

    @property
    def from_llm(self) -> bool:
        return self.source == "llm"


def retry_then_fallback(call: Callable[[list[str] | None], Any], validate: Callable[[Any], list[str]],
                        fallback: Callable[[], Any], *, retries: int = 1, event: str = "llm") -> Outcome:
    """`call(feedback)` asks the model (feedback = the previous attempt's errors, None the first time);
    `validate(answer)` returns the domain errors ([] = accepted); `fallback()` builds the rule-based answer.

    An unavailable model (timeout, network, refusal) goes straight to the fallback: a retry would wait again.
    """
    errors: list[list[str]] = []
    feedback: list[str] | None = None
    attempts = 0
    while attempts <= retries:
        attempts += 1
        try:
            answer = call(feedback)
        except LLMUnavailable as exc:
            errors.append([f"LLM indisponibil: {exc.reason}"])
            log.info(json.dumps({"event": f"{event}_unavailable", "reason": exc.reason}))
            break
        except LLMInvalid as exc:
            feedback = exc.errors
        else:
            feedback = validate(answer)
            if not feedback:
                return Outcome(answer, "llm", attempts, errors)
        errors.append(feedback)
        log.info(json.dumps({"event": f"{event}_rejected", "attempt": attempts, "errors": feedback[:5]},
                            ensure_ascii=False))
    return Outcome(fallback(), "fallback", attempts, errors)

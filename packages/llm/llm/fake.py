"""FakeLLM (T00 §3): what unit, integration and acceptance tests inject. It never calls a model.

Three modes, also mixable in one queue:
- recorded answer: a dict, or `FakeLLM.recorded("name")` from tests/fixtures/llm/<name>.json (saved from a real run);
- invalid answer: `BROKEN_JSON` (not JSON) or a dict that breaks the schema (validated like the real client);
- unavailable: `FakeLLM.unavailable()` (every call times out), or an `LLMUnavailable` in the queue.
"""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path
from typing import Any

from .client import LLMClient
from .errors import LLMInvalid, LLMUnavailable


class _Broken:
    def __repr__(self) -> str:
        return "BROKEN_JSON"


BROKEN_JSON = _Broken()


def fixtures_dir() -> Path:
    return Path(os.environ.get("LLM_FIXTURES_DIR") or Path.cwd() / "tests" / "fixtures" / "llm")


def load_fixture(name: str, directory: Path | None = None) -> Any:
    path = (directory or fixtures_dir()) / (name if name.endswith(".json") else f"{name}.json")
    return json.loads(path.read_text(encoding="utf-8"))["response"]


class FakeLLM(LLMClient):
    def __init__(self, *answers: Any, otherwise: Exception | None = None):
        """`answers` are used in order; when they run out, `otherwise` is raised (default: the test fails)."""
        self.answers = list(answers)
        self.otherwise = otherwise
        self.calls: list[dict] = []

    @property
    def prompts(self) -> list[str]:
        return [c["prompt"] for c in self.calls]

    @classmethod
    def recorded(cls, *names: str, directory: Path | None = None) -> FakeLLM:
        return cls(*(load_fixture(n, directory) for n in names))

    @classmethod
    def invalid(cls, times: int = 1) -> FakeLLM:
        return cls(*[BROKEN_JSON] * times)

    @classmethod
    def unavailable(cls, reason: str = "timeout") -> FakeLLM:
        return cls(otherwise=LLMUnavailable(reason))

    def _complete(self, prompt: str, schema: dict, *, prompt_version: str) -> Any:
        self.calls.append({"prompt": prompt, "schema": schema, "prompt_version": prompt_version})
        if not self.answers:
            if self.otherwise is None:
                raise AssertionError(f"FakeLLM: no answer left for call {len(self.calls)} ({prompt_version})")
            raise copy.copy(self.otherwise)
        answer = self.answers.pop(0)
        if isinstance(answer, BaseException):
            raise answer
        if answer is BROKEN_JSON:
            raise LLMInvalid(["JSON invalid: Expecting value (poziția 0)"], "{not json")
        return copy.deepcopy(answer)

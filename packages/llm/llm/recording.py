"""Demo mode (00 §11, DEMO_MODE=1): the first good answer to a prompt is saved; when the API does not answer
(10 s, no network) the saved answer is replayed. The files have the FakeLLM fixture format, so a recorded answer
can be copied into tests/fixtures/llm/ as it is."""
from __future__ import annotations

import hashlib
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .client import LLMClient
from .errors import LLMUnavailable

log = logging.getLogger("llm")


def cache_key(prompt: str, schema: dict) -> str:
    """sha256 of the prompt and the schema (canonical JSON)."""
    canonical = json.dumps(schema, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(f"{prompt}\n\x00\n{canonical}".encode()).hexdigest()


class RecordingLLM(LLMClient):
    def __init__(self, inner: LLMClient, cache_dir: Path):
        self.inner, self.cache_dir = inner, Path(cache_dir)

    def path(self, prompt: str, schema: dict) -> Path:
        return self.cache_dir / f"{cache_key(prompt, schema)}.json"

    def _complete(self, prompt: str, schema: dict, *, prompt_version: str) -> Any:
        path = self.path(prompt, schema)
        try:
            answer = self.inner.complete_json(prompt, schema, prompt_version=prompt_version)
        except LLMUnavailable as exc:
            if not path.is_file():
                raise
            log.warning(json.dumps({"event": "llm_replay", "prompt_version": prompt_version, "reason": exc.reason,
                                    "file": path.name}))
            return json.loads(path.read_text(encoding="utf-8"))["response"]
        if not path.is_file():  # saved at the first run, then kept as it is
            self._save(path, prompt, prompt_version, answer)
        return answer

    def _save(self, path: Path, prompt: str, prompt_version: str, answer: Any) -> None:
        record = {"prompt_version": prompt_version, "model": getattr(self.inner, "model", None),
                  "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                  "prompt": prompt, "response": answer}
        try:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8")
            tmp.replace(path)
        except OSError as exc:  # a read-only cache must not break the call
            log.warning(json.dumps({"event": "llm_record_failed", "error": str(exc)}))

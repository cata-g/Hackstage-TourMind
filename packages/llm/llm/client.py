"""`LLMClient` and the real implementation on the Claude API (00 §7: chosen at hour 0, configured in `.env`)."""
from __future__ import annotations

import json
import logging
import os
import time
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Mapping

from .errors import LLMInvalid, LLMUnavailable
from .schema import for_api, schema_errors

log = logging.getLogger("llm")

DEFAULT_MODEL = "claude-opus-5-5"
DEFAULT_TIMEOUT_SECONDS = 10.0  # 00 §11: the demo replays a recorded answer when the API is slower than this
# Thinking can't be turned off on this model; `low` keeps a short JSON answer inside the 10 s above.
DEFAULT_EFFORT = "low"
DEFAULT_CACHE_DIR = "/var/lib/tourmind/llm-cache"
MAX_TOKENS = 16000
FALLBACK_BETA = "server-side-fallback-2026-07-01"

SYSTEM = ("Ești un agent din TourMind, o aplicație pentru turnee de concerte. Răspunzi doar cu JSON, după schema "
          "dată. Folosești doar cifrele și numele din datele primite; nu inventezi cauze sau cifre.")


class LLMClient(ABC):
    """Injected into every agent. `complete_json` returns the answer validated against `schema`."""

    def complete_json(self, prompt: str, schema: dict, *, prompt_version: str) -> dict:
        raw = self._complete(prompt, schema, prompt_version=prompt_version)
        errors = schema_errors(raw, schema)
        if errors:
            raise LLMInvalid(errors, raw)
        return raw

    @abstractmethod
    def _complete(self, prompt: str, schema: dict, *, prompt_version: str) -> Any:
        """The parsed JSON answer, not yet validated. Raises LLMUnavailable or LLMInvalid."""

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> LLMClient:
        """The real client from `.env`; with DEMO_MODE=1, wrapped so answers are recorded and replayed (00 §11)."""
        env = os.environ if env is None else env
        demo = env.get("DEMO_MODE") == "1"
        client = ClaudeLLM(
            model=env.get("LLM_MODEL") or DEFAULT_MODEL,
            api_key=env.get("LLM_API_KEY") or None,
            timeout=float(env.get("LLM_TIMEOUT_SECONDS") or DEFAULT_TIMEOUT_SECONDS),
            effort=env.get("LLM_EFFORT") or DEFAULT_EFFORT,
            max_retries=0 if demo else 2,  # in the demo a slow API means: replay now, not in 30 s
        )
        if demo:
            from .recording import RecordingLLM
            return RecordingLLM(client, Path(env.get("LLM_CACHE_DIR") or DEFAULT_CACHE_DIR))
        return client


def configured(env: Mapping[str, str] | None = None) -> bool:
    """True when there are credentials for the API, or DEMO_MODE=1 (recorded answers can be replayed)."""
    env = os.environ if env is None else env
    return any(env.get(k) for k in ("LLM_API_KEY", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")) \
        or env.get("DEMO_MODE") == "1"


def client_from_env(env: Mapping[str, str] | None = None) -> LLMClient | None:
    """What services inject: None when nothing is configured, so agents go straight to their rule-based variant."""
    return LLMClient.from_env(env) if configured(env) else None


class ClaudeLLM(LLMClient):
    """Claude through the official SDK, with structured outputs. Every failure becomes LLMUnavailable/LLMInvalid."""

    def __init__(self, model: str = DEFAULT_MODEL, *, api_key: str | None = None,
                 timeout: float = DEFAULT_TIMEOUT_SECONDS, effort: str = DEFAULT_EFFORT, max_retries: int = 2):
        self.model, self.api_key, self.timeout, self.effort, self.max_retries = \
            model, api_key, timeout, effort, max_retries
        self._sdk = None

    def _client(self):
        import anthropic
        if self._sdk is None:
            # no api_key: the SDK reads ANTHROPIC_API_KEY / ANTHROPIC_AUTH_TOKEN / an `ant auth login` profile
            self._sdk = anthropic.Anthropic(api_key=self.api_key, timeout=self.timeout, max_retries=self.max_retries)
        return self._sdk

    def _send(self, prompt: str, schema: dict):
        """The only place that reaches the network (tests replace it, see tests/conftest.py)."""
        return self._client().beta.messages.create(
            model=self.model,
            max_tokens=MAX_TOKENS,
            system=SYSTEM,
            messages=[{"role": "user", "content": prompt}],
            output_config={"effort": self.effort, "format": {"type": "json_schema", "schema": for_api(schema)}},
            # on a policy decline the API re-runs the request on the model's default fallback
            betas=[FALLBACK_BETA],
            fallbacks="default",
        )

    def _complete(self, prompt: str, schema: dict, *, prompt_version: str) -> Any:
        import anthropic
        started = time.monotonic()
        try:
            response = self._send(prompt, schema)
        except anthropic.APITimeoutError as exc:
            raise LLMUnavailable("timeout") from exc
        except anthropic.APIConnectionError as exc:
            raise LLMUnavailable("connection") from exc
        except anthropic.AuthenticationError as exc:
            raise LLMUnavailable("authentication") from exc
        except anthropic.RateLimitError as exc:
            raise LLMUnavailable("rate_limit") from exc
        except anthropic.BadRequestError as exc:  # a schema the API rejects is a bug, but the demo must go on
            log.error(json.dumps({"event": "llm_bad_request", "prompt_version": prompt_version, "error": exc.message}))
            raise LLMUnavailable("bad_request") from exc
        except anthropic.APIStatusError as exc:
            raise LLMUnavailable(f"http_{exc.status_code}") from exc
        except anthropic.AnthropicError as exc:
            raise LLMUnavailable(f"client: {exc}") from exc
        except TypeError as exc:  # the SDK's "Could not resolve authentication method": no key, no profile
            if "authentication" not in str(exc):
                raise
            raise LLMUnavailable("no_credentials") from exc
        log.info(json.dumps({
            "event": "llm_call", "model": response.model, "prompt_version": prompt_version,
            "stop_reason": response.stop_reason, "ms": round((time.monotonic() - started) * 1000),
            "input_tokens": response.usage.input_tokens, "output_tokens": response.usage.output_tokens,
            "request_id": getattr(response, "_request_id", None)}))
        if response.stop_reason == "refusal":
            raise LLMUnavailable("refusal")
        text = "".join(block.text for block in response.content if block.type == "text")
        if response.stop_reason == "max_tokens":
            raise LLMInvalid([f"răspuns trunchiat (max_tokens = {MAX_TOKENS})"], text)
        try:
            return json.loads(text)
        except json.JSONDecodeError as exc:
            raise LLMInvalid([f"JSON invalid: {exc.msg} (poziția {exc.pos})"], text) from exc

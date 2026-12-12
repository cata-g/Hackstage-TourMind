"""The shared LLM client (issue #5). Every agent gets an `LLMClient` injected; tests inject `FakeLLM`.

    from llm import LLMClient, client_from_env, retry_then_fallback, check_numbers

- `LLMClient.complete_json(prompt, schema, *, prompt_version) -> dict`: the answer, validated against the schema.
  Raises `LLMUnavailable` (no answer: timeout, network, refusal, no credentials) or `LLMInvalid` (an answer that
  is not JSON or breaks the schema; `.errors` go back to the model as feedback).
- `retry_then_fallback`: one retry with the errors as feedback, then the rule-based variant (00 §6.4).
- `check_numbers`: every number in a generated text must exist in the source data (00 §6.5).
"""
from .client import ClaudeLLM, LLMClient, client_from_env, configured
from .errors import LLMError, LLMInvalid, LLMUnavailable
from .fake import BROKEN_JSON, FakeLLM
from .numbers import check_numbers, numbers_in
from .recording import RecordingLLM, cache_key
from .retry import Outcome, retry_then_fallback
from .schema import for_api, schema_errors

__all__ = [
    "BROKEN_JSON", "ClaudeLLM", "FakeLLM", "LLMClient", "LLMError", "LLMInvalid", "LLMUnavailable", "Outcome",
    "RecordingLLM", "cache_key", "check_numbers", "client_from_env", "configured", "for_api", "numbers_in",
    "retry_then_fallback", "schema_errors",
]

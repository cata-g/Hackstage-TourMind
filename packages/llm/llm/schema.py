"""JSON Schema helpers: local validation (the contract is the source of truth) and the subset sent to the API."""
from __future__ import annotations

import copy
from typing import Any

from jsonschema.validators import Draft202012Validator

# structured outputs ignore or reject these; they are still checked locally by `schema_errors`
_UNSUPPORTED = {"$schema", "$id", "minLength", "maxLength", "pattern", "minimum", "maximum", "exclusiveMinimum",
                "exclusiveMaximum", "multipleOf", "minItems", "maxItems", "uniqueItems"}


def schema_errors(value: Any, schema: dict) -> list[str]:
    """Readable violations, as `schema: <path>: <message>` (the same form the agents already feed back)."""
    errors = sorted(Draft202012Validator(schema).iter_errors(value), key=lambda e: list(e.absolute_path))
    return [f"schema: {'/'.join(map(str, e.absolute_path)) or '(rădăcină)'}: {e.message}" for e in errors]


def for_api(schema: dict) -> dict:
    """The contract schema without the keywords structured outputs do not support."""
    def strip(node: Any) -> Any:
        if isinstance(node, dict):
            return {k: strip(v) for k, v in node.items() if k not in _UNSUPPORTED}
        if isinstance(node, list):
            return [strip(v) for v in node]
        return node
    return strip(copy.deepcopy(schema))

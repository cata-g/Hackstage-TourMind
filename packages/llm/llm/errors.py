class LLMError(Exception):
    """Base class: the caller falls back to its rule-based variant or template."""


class LLMUnavailable(LLMError):
    """No usable answer: timeout, network, rate limit, refusal, missing credentials. Not worth a retry."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


class LLMInvalid(LLMError):
    """An answer that is not valid JSON or breaks the schema. `errors` are fed back to the model on the retry."""

    def __init__(self, errors: list[str], raw: object = None):
        super().__init__("; ".join(errors))
        self.errors = list(errors)
        self.raw = raw

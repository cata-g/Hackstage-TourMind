"""Scripted LLM for the Tour Radar tests until the shared FakeLLM of #5 lands (packages/llm)."""
import copy


class ScriptedLLM:
    """Returns the queued answers in order; a queued exception is raised (LLM unavailable). Never calls a model."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.prompts = []

    def complete_json(self, prompt, schema, *, prompt_version):
        self.prompts.append(prompt)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return copy.deepcopy(answer)

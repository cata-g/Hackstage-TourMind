"""#5: the shared LLM client, FakeLLM, demo recording, check_numbers, retry_then_fallback (T00 §3, 00 §6, §11)."""
import json
from types import SimpleNamespace

import anthropic
import httpx2
import pytest

from llm import (BROKEN_JSON, ClaudeLLM, FakeLLM, LLMClient, LLMInvalid, LLMUnavailable, RecordingLLM, cache_key,
                 check_numbers, client_from_env, configured, for_api, retry_then_fallback)

SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["caption", "score"],
    "properties": {"caption": {"type": "string", "minLength": 1, "maxLength": 40},
                   "score": {"type": "number", "minimum": 0, "maximum": 1}},
}
GOOD = {"caption": "Cluj · 0,62", "score": 0.62}
REQUEST = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")


class FakeSDK:
    """Stands in for anthropic.Anthropic: records the request, answers or raises."""

    def __init__(self, text=json.dumps(GOOD), stop_reason="end_turn", error=None):
        self.text, self.stop_reason, self.error, self.requests = text, stop_reason, error, []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self.create))

    def create(self, **kwargs):
        self.requests.append(kwargs)
        if self.error:
            raise self.error
        return SimpleNamespace(
            model="claude-opus-5-5", stop_reason=self.stop_reason, usage=SimpleNamespace(input_tokens=10, output_tokens=5),
            content=[SimpleNamespace(type="thinking", thinking=""), SimpleNamespace(type="text", text=self.text)])


def claude(sdk: FakeSDK, **kwargs) -> ClaudeLLM:
    client = ClaudeLLM(**kwargs)
    client._client = lambda: sdk  # the instance attribute wins over the guarded class method
    return client


# ---------------------------------------------------------------- the real model is out of reach in tests


def test_llm_client_real_model_cannot_be_called_from_a_test(real_model_guard):
    client = LLMClient.from_env({"LLM_API_KEY": "sk-test-not-a-key"})
    with pytest.raises(real_model_guard.error):
        client.complete_json("x", SCHEMA, prompt_version="t")
    with pytest.raises(real_model_guard.error):
        anthropic.Anthropic(api_key="sk-test-not-a-key")
    assert len(real_model_guard.calls) == 2
    real_model_guard.calls.clear()  # expected here; anywhere else the teardown fails the test


# ---------------------------------------------------------------- FakeLLM, three modes


def test_llm_client_fake_recorded_answer():
    fake = FakeLLM.recorded("tr_setlist_brasov")
    answer = fake.complete_json("p", json.load(open("contracts/json/setlist_proposal.schema.json")),
                                prompt_version="setlist_v1")
    assert answer["data_basis"] == "1 concert (Cluj, date demonstrative)"
    assert fake.calls[0]["prompt_version"] == "setlist_v1" and fake.prompts == ["p"]


def test_llm_client_fake_invalid_answers():
    with pytest.raises(LLMInvalid) as broken:
        FakeLLM(BROKEN_JSON).complete_json("p", SCHEMA, prompt_version="t")
    assert broken.value.errors[0].startswith("JSON invalid")
    with pytest.raises(LLMInvalid) as breaks_schema:
        FakeLLM({"caption": "x" * 41, "score": 2}).complete_json("p", SCHEMA, prompt_version="t")
    assert breaks_schema.value.errors == [
        f"schema: caption: '{'x' * 41}' is too long", "schema: score: 2 is greater than the maximum of 1"]
    assert len(FakeLLM.invalid(times=2).answers) == 2


def test_llm_client_fake_unavailable_and_exhausted():
    fake = FakeLLM.unavailable()
    for _ in range(3):
        with pytest.raises(LLMUnavailable, match="timeout"):
            fake.complete_json("p", SCHEMA, prompt_version="t")
    with pytest.raises(AssertionError, match="no answer left"):  # a test that asks more than it scripted fails
        FakeLLM().complete_json("p", SCHEMA, prompt_version="t")


# ---------------------------------------------------------------- the Claude client, without the network


def test_llm_client_claude_request_and_answer():
    sdk = FakeSDK()
    assert claude(sdk, model="claude-opus-5-5", effort="low").complete_json("Datele: …", SCHEMA,
                                                                           prompt_version="t") == GOOD
    request = sdk.requests[0]
    assert request["model"] == "claude-opus-5-5" and request["messages"] == [{"role": "user", "content": "Datele: …"}]
    assert request["output_config"]["effort"] == "low"
    sent = request["output_config"]["format"]
    assert sent["type"] == "json_schema" and sent["schema"] == for_api(SCHEMA)
    assert "maxLength" not in json.dumps(sent["schema"]) and sent["schema"]["additionalProperties"] is False
    assert (request["fallbacks"], request["betas"]) == ("default", ["server-side-fallback-2026-07-01"])
    assert "thinking" not in request and "temperature" not in request


def test_llm_client_claude_validates_against_the_full_contract():
    # structured outputs do not enforce maxLength: the local validation does
    with pytest.raises(LLMInvalid, match="too long"):
        claude(FakeSDK(json.dumps({"caption": "x" * 41, "score": 0.5}))).complete_json("p", SCHEMA, prompt_version="t")
    with pytest.raises(LLMInvalid, match="JSON invalid"):
        claude(FakeSDK("{not json")).complete_json("p", SCHEMA, prompt_version="t")
    with pytest.raises(LLMInvalid, match="trunchiat"):
        claude(FakeSDK('{"caption": "Cl', stop_reason="max_tokens")).complete_json("p", SCHEMA, prompt_version="t")


@pytest.mark.parametrize("error, reason", [
    (anthropic.APITimeoutError(request=REQUEST), "timeout"),
    (anthropic.APIConnectionError(request=REQUEST), "connection"),
    (anthropic.RateLimitError("slow down", response=httpx2.Response(429, request=REQUEST), body=None), "rate_limit"),
    (anthropic.AuthenticationError("bad key", response=httpx2.Response(401, request=REQUEST), body=None),
     "authentication"),
    (anthropic.InternalServerError("oops", response=httpx2.Response(529, request=REQUEST), body=None), "http_529"),
])
def test_llm_client_claude_failures_are_unavailable(error, reason):
    with pytest.raises(LLMUnavailable) as exc:
        claude(FakeSDK(error=error)).complete_json("p", SCHEMA, prompt_version="t")
    assert exc.value.reason == reason


def test_llm_client_claude_without_credentials_is_unavailable():
    error = TypeError("Could not resolve authentication method. Expected one of api_key, auth_token, or credentials")
    with pytest.raises(LLMUnavailable, match="no_credentials"):
        claude(FakeSDK(error=error)).complete_json("p", SCHEMA, prompt_version="t")
    with pytest.raises(TypeError, match="other"):  # a real bug is not hidden
        claude(FakeSDK(error=TypeError("other"))).complete_json("p", SCHEMA, prompt_version="t")


def test_llm_client_claude_refusal_is_unavailable():
    with pytest.raises(LLMUnavailable, match="refusal"):
        claude(FakeSDK("", stop_reason="refusal")).complete_json("p", SCHEMA, prompt_version="t")


def test_llm_client_from_env():
    client = LLMClient.from_env({"LLM_API_KEY": "k", "LLM_MODEL": "claude-sonnet-5-5", "LLM_TIMEOUT_SECONDS": "7"})
    assert isinstance(client, ClaudeLLM)
    assert (client.model, client.api_key, client.timeout, client.effort, client.max_retries) == \
        ("claude-sonnet-5-5", "k", 7.0, "low", 2)
    default = LLMClient.from_env({})
    assert (default.model, default.api_key, default.timeout) == ("claude-opus-5-5", None, 10.0)
    assert client_from_env({}) is None and not configured({"LLM_MODEL": "x"})  # agents go straight to the rules
    assert configured({"ANTHROPIC_API_KEY": "k"}) and configured({"DEMO_MODE": "1"})


# ---------------------------------------------------------------- demo mode: record, then replay without network


def test_llm_client_demo_mode_replays_when_the_network_is_cut(tmp_path):
    env = {"DEMO_MODE": "1", "LLM_API_KEY": "k", "LLM_CACHE_DIR": str(tmp_path)}
    client = LLMClient.from_env(env)
    assert isinstance(client, RecordingLLM) and client.inner.max_retries == 0  # no 30 s of retries on stage
    client.inner._client = lambda: FakeSDK()
    assert client.complete_json("scenariul demo", SCHEMA, prompt_version="t") == GOOD  # first run: saved
    saved = json.loads((tmp_path / f"{cache_key('scenariul demo', SCHEMA)}.json").read_text())
    assert saved["response"] == GOOD and saved["prompt_version"] == "t" and saved["prompt"] == "scenariul demo"

    client.inner._client = lambda: FakeSDK(error=anthropic.APIConnectionError(request=REQUEST))  # network cut
    assert client.complete_json("scenariul demo", SCHEMA, prompt_version="t") == GOOD  # replayed
    with pytest.raises(LLMUnavailable):  # a prompt never recorded cannot be replayed
        client.complete_json("altă întrebare", SCHEMA, prompt_version="t")


def test_llm_client_demo_mode_keeps_the_first_recording(tmp_path):
    recording = RecordingLLM(FakeLLM(GOOD, {"caption": "alt text", "score": 0.5}), tmp_path)
    recording.complete_json("p", SCHEMA, prompt_version="t")
    assert recording.complete_json("p", SCHEMA, prompt_version="t")["caption"] == "alt text"  # live answer used
    assert json.loads(recording.path("p", SCHEMA).read_text())["response"] == GOOD  # the file stays the first one
    assert cache_key("p", SCHEMA) != cache_key("p", {**SCHEMA, "required": ["caption"]})  # key = prompt + schema


# ---------------------------------------------------------------- check_numbers


def test_llm_client_check_numbers_accepts_rounding():
    data = {"mean": 0.6164, "moment": {"title": "Ecou", "mean": 0.88}}
    assert check_numbers("Cluj · 0,62 · «Ecou» (0,88)", data) == []
    assert check_numbers("62% din public", data) == []  # value × 100, rounded


def test_llm_client_check_numbers_rejects_what_is_not_in_the_data():
    data = {"scores": [0.33, 0.29, 0.81, 0.88]}
    assert check_numbers("Doi a avut 0,71, Foc 0,81", data) == ["0,71"]
    assert check_numbers("0,9 și 0,3", data) == [] and check_numbers("0,7", data) == ["0,7"]  # one decimal written
    assert check_numbers("62%", {"sold": 0.4}) == ["62%"]


def test_llm_client_check_numbers_romanian_formats():
    data = {"capacity": 1200, "sold_pct": 0.155, "date": "2027-03-20", "projected": 644.6}
    assert check_numbers("1.200 de locuri, 15,5% vândut, pe 20 martie 2027", data) == []
    assert check_numbers("aproximativ 645 de bilete", data) == []
    assert check_numbers("1.250 de locuri", data) == ["1.250"]
    assert check_numbers("aproximativ 650 de bilete", data) == ["650"]
    assert check_numbers("aproximativ 650 de bilete", data, tolerance=10) == []
    assert check_numbers("fără cifre", data) == []


# ---------------------------------------------------------------- retry_then_fallback


def _flow(llm, validate=lambda answer: [] if answer["score"] <= 0.9 else ["scorul nu e în date"]):
    def ask(feedback):
        prompt = "p" + (f" | corectează: {feedback}" if feedback else "")
        return llm.complete_json(prompt, SCHEMA, prompt_version="t")
    return retry_then_fallback(ask, validate, lambda: {"caption": "din șablon", "score": 0.0})


def test_llm_client_retry_accepts_a_good_first_answer():
    outcome = _flow(FakeLLM(GOOD))
    assert (outcome.value, outcome.source, outcome.attempts, outcome.errors) == (GOOD, "llm", 1, [])


def test_llm_client_retry_feeds_the_errors_back():
    llm = FakeLLM({"caption": "x", "score": 0.95}, GOOD)
    outcome = _flow(llm)
    assert (outcome.source, outcome.attempts, outcome.errors) == ("llm", 2, [["scorul nu e în date"]])
    assert "scorul nu e în date" in llm.prompts[1] and "corectează" not in llm.prompts[0]


def test_llm_client_retry_schema_errors_are_feedback_too():
    llm = FakeLLM(BROKEN_JSON, GOOD)
    assert _flow(llm).attempts == 2 and "JSON invalid" in llm.prompts[1]


def test_llm_client_retry_twice_wrong_then_fallback():
    outcome = _flow(FakeLLM({"caption": "x", "score": 0.95}, {"caption": "y", "score": 0.99}))
    assert (outcome.value["caption"], outcome.source, outcome.attempts, len(outcome.errors)) == \
        ("din șablon", "fallback", 2, 2)


def test_llm_client_retry_unavailable_goes_straight_to_the_fallback():
    llm = FakeLLM.unavailable()
    outcome = _flow(llm)
    assert (outcome.source, outcome.attempts, outcome.errors, len(llm.calls)) == \
        ("fallback", 1, [["LLM indisponibil: timeout"]], 1)

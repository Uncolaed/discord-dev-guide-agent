from typing import ClassVar

import pytest
from langgraph.errors import GraphRecursionError

from agent.errors import describe


class FakeProviderError(Exception):
    """Mimics an OpenAI-compatible API error: message + status + body code."""

    def __init__(self, message: str, status_code: int | None = None, code: str | None = None):
        super().__init__(message)
        self.status_code = status_code
        self.code = code


@pytest.mark.parametrize(
    "error, kind",
    [
        (FakeProviderError("Invalid API Key", 401), "auth"),
        (FakeProviderError("Unauthorized", 401, "invalid_api_key"), "auth"),
        (FakeProviderError("Incorrect API key provided", None), "auth"),
        (FakeProviderError("You have no credits remaining", 402), "credits"),
        (FakeProviderError("Rate limit reached", 429, "insufficient_quota"), "credits"),
        (FakeProviderError("insufficient_quota", 429), "credits"),
        (FakeProviderError("Your balance is zero", 429, "billing_hard_limit_reached"), "credits"),
        (FakeProviderError("Rate limit reached for requests", 429), "rate_limit"),
        (FakeProviderError("Model not allowed", 403), "permission"),
        (FakeProviderError("The model does not exist", 404), "model"),
        (FakeProviderError("Bad request", 400), "unknown"),
        (FakeProviderError("upstream exploded", 503), "server"),
        (GraphRecursionError("limit"), "loop"),
    ],
)
def test_failures_are_classified(error, kind):
    assert describe(error).kind == kind


def test_the_three_meanings_of_429_are_told_apart():
    """429 can mean slow down, free-tier exhausted, or no money. Each needs its own advice."""
    too_fast = describe(FakeProviderError("Please slow down", 429))
    free_tier_done = describe(
        FakeProviderError("You exceeded your current quota, please check your plan", 429, "RESOURCE_EXHAUSTED")
    )
    no_money = describe(FakeProviderError("You exceeded your current quota", 429, "insufficient_quota"))

    assert too_fast.kind == "rate_limit"
    assert free_tier_done.kind == "quota"
    assert no_money.kind == "credits"
    assert len({too_fast.fix, free_tier_done.fix, no_money.fix}) == 3


def test_gemini_signals_a_bad_key_with_400():
    """Gemini returns 400 API_KEY_INVALID rather than 401."""
    problem = describe(FakeProviderError("API key not valid. Please pass a valid API key.", 400, "API_KEY_INVALID"))
    assert problem.kind == "auth"
    assert problem.needs_new_key


def test_only_key_problems_ask_for_a_new_key():
    assert describe(FakeProviderError("bad key", 401)).needs_new_key
    assert not describe(FakeProviderError("slow down", 429)).needs_new_key
    assert describe(FakeProviderError("slow down", 429)).retry_later
    assert not describe(FakeProviderError("bad key", 401)).retry_later


def test_network_failures_are_named_clearly():
    class APIConnectionError(Exception):
        pass

    class APITimeoutError(Exception):
        pass

    assert describe(APIConnectionError("Connection error.")).kind == "network"
    assert describe(APITimeoutError("Request timed out.")).kind == "network"


def test_unknown_failures_keep_the_original_text():
    problem = describe(ValueError("something odd"))
    assert problem.kind == "unknown"
    assert "something odd" in problem.message


def test_missing_key_is_reported_by_make_llm(monkeypatch):
    from agent.llm import make_llm

    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="No API key"):
        make_llm()


class BodyError(Exception):
    """shaped like a real OpenAI-compatible error: generic str, detail in .body"""

    status_code = 400
    code = None
    body: ClassVar[list] = [{"error": {"code": 400, "message": "Please pass a valid API key", "status": "INVALID_ARGUMENT"}}]


def test_detail_is_read_from_the_body_not_just_str():
    """Clients stringify as 'Error code: 400'; the message lives in .body."""
    assert str(BodyError("Error code: 400")) == "Error code: 400"
    assert describe(BodyError("Error code: 400")).kind == "auth"


def test_retired_model_error_names_the_replacement():
    class Retired(Exception):
        status_code = 404
        code = None
        body: ClassVar[list] = [{"error": {"code": 404, "message": "models/gemini-2.5-flash is no longer available. Please update your code to use models/gemini-3.5-flash-lite"}}]

    problem = describe(Retired("Error code: 404"))
    assert problem.kind == "model"
    assert "gemini-3.5-flash-lite" in problem.fix


def test_google_rate_limit_error_has_no_status_code_but_is_still_a_quota():
    """langchain-google-genai raises GoogleRateLimitError with no .status_code."""
    class GoogleRateLimitError(Exception):
        pass

    error = GoogleRateLimitError(
        "Error calling model 'gemini-3.5-flash' (RESOURCE_EXHAUSTED): 429 RESOURCE_EXHAUSTED. "
        "{'error': {'code': 429, 'message': 'You exceeded your current quota, please check your "
        "plan and billing details.'}}"
    )
    assert not hasattr(error, "status_code") or error.status_code is None
    problem = describe(error)
    assert problem.kind == "quota"
    assert "billing" not in problem.fix.lower(), "free-tier limits are not a billing problem"


def test_openai_insufficient_quota_is_still_billing():
    problem = describe(FakeProviderError("You exceeded your current quota", 429, "insufficient_quota"))
    assert problem.kind == "credits"

"""Turn provider exceptions into something the person at the terminal can act on.

An OpenAI-compatible client raises a different class per failure mode, and the
useful information is the HTTP status plus the error code in the body. "Not
enough credits" and "too many requests" are both 429, so the body decides.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Problem:
    kind: str  # auth | credits | rate_limit | permission | model | network | server | loop | unknown
    message: str
    fix: str

    @property
    def needs_new_key(self) -> bool:
        return self.kind in {"auth", "permission"}

    @property
    def retry_later(self) -> bool:
        return self.kind in {"rate_limit", "quota", "server", "network"}


BILLING_HINTS = ("insufficient_quota", "billing_hard_limit", "credit balance", "no credits", "payment required", "hard limit", "balance is zero")
USAGE_HINTS = ("resource_exhausted", "quota", "exceeded your current")
AUTH_HINTS = (
    "invalid_api_key",
    "api_key_invalid",
    "api key not valid",
    "valid api key",  # Gemini: "Please pass a valid API key"
    "incorrect api key",
    "invalid api key",
    "unauthorized",
    "unauthenticated",
    "invalid_argument",
    "no api key",
)


def describe(error: BaseException) -> Problem:
    try:
        from langgraph.errors import GraphRecursionError

        if isinstance(error, GraphRecursionError):
            return Problem(
                "loop",
                "The agent kept calling tools and hit the step limit.",
                "Ask a narrower question, or raise RECURSION_LIMIT in agent/graph.py.",
            )
    except ImportError:  # langgraph always present here, but don't fail on the import
        pass

    status = getattr(error, "status_code", None)
    code = str(getattr(error, "code", "") or "")
    if status is None:
        # Google's SDK raises without status_code but puts "429" in the message.
        import re as _re

        found = _re.search(r"\b([45]\d\d)\b", f"{error}")
        status = int(found.group(1)) if found else None
    # OpenAI-compatible clients put the real message in .body; str(error) is only
    # "Error code: 400", which makes text matching useless on its own.
    body = repr(getattr(error, "body", "") or "")
    text = f"{type(error).__name__} {error} {code} {body}".lower()

    # Some providers signal a bad key with 400 instead of 401 (Gemini does).
    if status == 401 or any(hint in text for hint in AUTH_HINTS):
        return Problem(
            "auth",
            "The API key was rejected.",
            "Check the key, or generate a new one and set it again.",
        )
    if status == 402 or any(hint in text for hint in BILLING_HINTS):
        return Problem(
            "credits",
            "The provider says there is no credit or billing capacity left.",
            "Add credits or switch to a free model/key in .env, then run again.",
        )
    if status == 429:
        # Gemini says "check your plan and billing details" on a *usage* limit, so
        # RESOURCE_EXHAUSTED decides before any billing wording does.
        if "resource_exhausted" in text or any(hint in text for hint in USAGE_HINTS):
            return Problem(
                "quota",
                "The free-tier usage limit for this key is used up.",
                "Wait for the limit to reset, or use another key or provider. The corpus and index are unaffected.",
            )
        return Problem(
            "rate_limit",
            "Rate limited by the provider.",
            "Wait a minute and retry; free tiers have per-minute caps.",
        )
    if status == 403:
        return Problem(
            "permission",
            "The key is valid but not allowed to use this model.",
            "Try another model via LLM_MODEL in .env, or use a different key.",
        )
    if status == 404:
        # Providers often name the replacement in the error body.
        import re

        suggested = re.search(r"use models?/([\w.\-]+)", body)
        fix = (
            f"Set LLM_MODEL={suggested.group(1)} in .env (the provider suggests that model)."
            if suggested
            else "Set LLM_MODEL in .env to one your account can use."
        )
        return Problem("model", "The configured model was not found or has been retired.", fix)
    if status == 400:
        return Problem(
            "unknown",
            "The provider rejected the request.",
            "Usually a malformed request or model name; the message above has the detail.",
        )
    if isinstance(status, int) and status >= 500:
        return Problem(
            "server",
            "The provider had a server error (5xx).",
            "Not your fault. Retry shortly.",
        )
    if "timeout" in type(error).__name__.lower() or "timed out" in text:
        return Problem(
            "network",
            "The request timed out.",
            "Check the connection, then retry.",
        )
    if "connection" in type(error).__name__.lower() or "connection" in text:
        return Problem(
            "network",
            "Could not reach the provider.",
            "Check the network or proxy, then retry.",
        )
    return Problem(
        "unknown",
        f"{type(error).__name__}: {error}",
        "Unexpected failure. The message above is all the provider gave us.",
    )

"""Provider resolution for Groq, Gemini and OpenAI.

Groq and OpenAI go through one OpenAI-compatible client. Gemini does not: its
compatible endpoint drops the `thought_signature` that Gemini 3 requires on
function calls, so every tool round trip fails there with a 400 (see make_llm).

A provider is chosen by whichever key variable is set, or by the key's own prefix
(gsk_, AIza/AQ., sk-) when it is pasted at the prompt. LLM_MODEL and LLM_BASE_URL
override either choice, which is also how an unlisted OpenAI-compatible endpoint
is used.
"""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Provider:
    name: str
    key_env: tuple[str, ...]
    base_url: str
    model: str
    signup: str


PROVIDERS: tuple[Provider, ...] = (
    Provider(
        "groq",
        ("GROQ_API_KEY",),
        "https://api.groq.com/openai/v1",
        "llama-3.3-70b-versatile",
        "https://console.groq.com/keys",
    ),
    Provider(
        "gemini",
        ("GEMINI_API_KEY", "GOOGLE_API_KEY"),
        "https://generativelanguage.googleapis.com/v1beta/openai/",
        "gemini-3.5-flash-lite",
        "https://aistudio.google.com/apikey",
    ),
    Provider(
        "openai",
        ("OPENAI_API_KEY",),
        "https://api.openai.com/v1",
        "gpt-4o-mini",
        "https://platform.openai.com/api-keys",
    ),
)

BY_NAME = {provider.name: provider for provider in PROVIDERS}
NO_KEY = (
    "No API key found. Set one of GROQ_API_KEY, GEMINI_API_KEY or OPENAI_API_KEY in .env,\n"
    "or run the CLI and paste a key when asked."
)


def key_prefix_provider(key: str) -> Provider | None:
    """Groq keys start with gsk_, OpenAI with sk-, and Gemini with either AIza or AQ."""
    if key.startswith("gsk_"):
        return BY_NAME["groq"]
    if key.startswith(("AIza", "AQ.")):
        return BY_NAME["gemini"]
    if key.startswith("sk-"):
        return BY_NAME["openai"]
    return None


def detect() -> tuple[Provider, str] | None:
    """First provider with a key in the environment.

    Provider key variables are checked in table order, so GROQ_API_KEY wins when
    several are set. LLM_API_KEY is the escape hatch for a custom endpoint and only
    resolves when its prefix names a provider or LLM_BASE_URL is set.
    """
    for provider in PROVIDERS:
        for variable in provider.key_env:
            key = os.getenv(variable)
            if key:
                return provider, key

    key = os.getenv("LLM_API_KEY")
    if key:
        known = key_prefix_provider(key)
        if known:  # the key itself says which provider it belongs to
            return known, key
        base = os.getenv("LLM_BASE_URL")
        if base:
            return Provider("custom", ("LLM_API_KEY",), base, os.getenv("LLM_MODEL", "gpt-4o-mini"), ""), key
        # Unplaceable: a provider is not guessed from an unknown key shape.
        return None
    return None


def misconfiguration() -> str | None:
    """Explain a key that is set but cannot be used, instead of failing later."""
    if os.getenv("LLM_API_KEY") and not os.getenv("LLM_BASE_URL") and not key_prefix_provider(os.getenv("LLM_API_KEY", "")):
        return (
            "LLM_API_KEY is set but its format is not recognised (expected gsk_, AIza, AQ. or sk-).\n"
            "Set LLM_BASE_URL and LLM_MODEL as well, or use GROQ_API_KEY / GEMINI_API_KEY / OPENAI_API_KEY."
        )
    return None


def describe_options() -> str:
    return "\n".join(f"  {p.name:7} {p.signup}" for p in PROVIDERS)


def make_llm(api_key: str | None = None, provider: Provider | None = None, model: str | None = None):
    """Build the chat client. Env overrides: LLM_MODEL, LLM_BASE_URL.

    Gemini uses its native SDK: the OpenAI-compatible endpoint drops the
    `thought_signature` that Gemini 3 requires on function calls, so every tool
    round trip fails there with a 400.
    """
    from langchain_openai import ChatOpenAI

    def _gemini(key: str, model: str):
        from langchain_google_genai import ChatGoogleGenerativeAI

        # max_retries stays low: the default retries a 429 with backoff for minutes,
        # which looks like a hang. Failing fast lets the CLI give clear advice.
        return ChatGoogleGenerativeAI(
            model=model, google_api_key=key, max_retries=2, timeout=90, streaming=True
        )

    if api_key:
        resolved = provider or key_prefix_provider(api_key)
        if resolved is None:
            base = os.getenv("LLM_BASE_URL")
            if not base:
                raise RuntimeError(
                    "That key's prefix is not a known provider (gsk_, AIza, sk-).\n"
                    "Set LLM_BASE_URL and LLM_MODEL for a custom OpenAI-compatible endpoint."
                )
            resolved = Provider("custom", ("LLM_API_KEY",), base, os.getenv("LLM_MODEL", "gpt-4o-mini"), "")
    else:
        found = detect()
        if found is None:
            raise RuntimeError(NO_KEY)
        resolved, api_key = found

    model = model or os.getenv("LLM_MODEL") or resolved.model
    if resolved.name == "gemini" and not os.getenv("LLM_BASE_URL"):
        return _gemini(api_key, model)

    return ChatOpenAI(
        model=model,
        base_url=os.getenv("LLM_BASE_URL") or resolved.base_url,
        api_key=api_key,
        temperature=0,
        timeout=60,
        max_retries=1,
        streaming=True,
    )

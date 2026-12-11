import pytest

from agent.llm import PROVIDERS, detect, key_prefix_provider, make_llm, misconfiguration


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for variable in ("GROQ_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY", "OPENAI_API_KEY", "LLM_API_KEY", "LLM_MODEL", "LLM_BASE_URL"):
        monkeypatch.delenv(variable, raising=False)


def test_each_provider_is_reachable_by_its_own_key_variable(monkeypatch):
    for provider in PROVIDERS:
        monkeypatch.setenv(provider.key_env[0], f"{provider.name}-key")
        found = detect()
        assert found is not None
        assert found[0].name == provider.name
        monkeypatch.delenv(provider.key_env[0])


def test_key_prefix_identifies_the_provider():
    assert key_prefix_provider("gsk_abc").name == "groq"
    assert key_prefix_provider("AIzaSyABC").name == "gemini"
    assert key_prefix_provider("sk-proj-abc").name == "openai"
    assert key_prefix_provider("mystery") is None


def test_gemini_uses_the_native_sdk_not_the_compat_endpoint():
    """The OpenAI-compatible endpoint drops the thought_signature Gemini 3 needs for tools."""
    llm = make_llm("AIza-fake", key_prefix_provider("AIza-fake"))
    assert type(llm).__name__ == "ChatGoogleGenerativeAI"
    assert llm.model == "gemini-3.5-flash-lite"


def test_gemini_still_honours_an_explicit_base_url(monkeypatch):
    """A custom base URL means the caller knows better: use the OpenAI client."""
    monkeypatch.setenv("LLM_BASE_URL", "https://example.test/v1")
    llm = make_llm("AIza-fake", key_prefix_provider("AIza-fake"))
    assert type(llm).__name__ == "ChatOpenAI"


def test_groq_is_the_default_when_several_keys_exist(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "AIza-fake")
    monkeypatch.setenv("GROQ_API_KEY", "gsk_fake")
    assert detect()[0].name == "groq"


def test_env_overrides_model_and_base_url(monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "gemini-2.5-pro")
    monkeypatch.setenv("LLM_BASE_URL", "https://example.test/v1")
    llm = make_llm("AIza-fake", key_prefix_provider("AIza-fake"))
    assert llm.model_name == "gemini-2.5-pro"
    assert "example.test" in str(llm.openai_api_base)


def test_unknown_prefix_without_base_url_is_a_clear_error():
    with pytest.raises(RuntimeError, match="LLM_BASE_URL"):
        make_llm("mystery-key", None)


def test_unknown_prefix_with_base_url_is_accepted(monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "https://localhost:8000/v1")
    assert make_llm("mystery-key", None).model_name


def test_unplaceable_llm_api_key_does_not_crash(monkeypatch):
    """An unrecognised key with no base URL must fall through to the prompt."""
    monkeypatch.setenv("LLM_API_KEY", "mystery-key")
    assert detect() is None
    assert "LLM_BASE_URL" in misconfiguration()


def test_llm_api_key_with_a_known_prefix_resolves_the_provider(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "AQ.ab8rn6example")
    provider, key = detect()
    assert provider.name == "gemini"
    assert key.startswith("AQ.")


def test_new_gemini_keys_are_recognised():
    assert key_prefix_provider("AQ.ab8rn6example").name == "gemini"
    assert key_prefix_provider("AIzaSyExample").name == "gemini"


def test_no_key_at_all_explains_the_options():
    with pytest.raises(RuntimeError, match="GEMINI_API_KEY"):
        make_llm()

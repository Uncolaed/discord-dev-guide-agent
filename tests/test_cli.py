import pytest

from agent import cli


def test_ctrl_c_during_a_turn_returns_to_the_prompt(monkeypatch):
    """Ctrl-C in the middle of a request must not end the session."""
    def boom(*args, **kwargs):
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "run_turn", boom)
    inputs = iter(["tell me the time", "/quit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))
    monkeypatch.setattr(cli, "record", lambda trace: pytest.fail("interrupted turns are not recorded"))

    assert cli.serve(object()) == 0


def test_a_provider_error_is_reported_and_the_session_continues(monkeypatch):
    calls = {"n": 0}

    def boom(*args, **kwargs):
        calls["n"] += 1
        raise RuntimeError("provider fell over")

    monkeypatch.setattr(cli, "run_turn", boom)
    monkeypatch.setattr(cli, "record", lambda trace: None)
    inputs = iter(["question one", "question two", "/quit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    assert cli.serve(object()) == 0
    assert calls["n"] == 2


def test_provider_flag_forces_a_provider(monkeypatch):
    from agent.llm import BY_NAME

    monkeypatch.setenv("GROQ_API_KEY", "gsk_test")
    monkeypatch.setenv("GEMINI_API_KEY", "AIza_test")
    provider, key = cli.resolve_credentials(forced=BY_NAME["groq"])
    assert provider.name == "groq" and key == "gsk_test"


def test_provider_flag_argument_is_parsed():
    args = cli.parse_args(["--provider", "gemini", "--model", "gemini-3.5-flash-lite"])
    assert args.provider == "gemini"
    assert args.model == "gemini-3.5-flash-lite"


def test_unknown_provider_is_rejected():
    with pytest.raises(SystemExit):
        cli.parse_args(["--provider", "nope"])


def test_auth_failure_rebuilds_with_the_requested_model(monkeypatch):
    """--model must survive a bad key, otherwise the retry silently changes model."""
    seen = {}

    class AuthError(Exception):
        status_code = 401

    def boom(*args, **kwargs):
        raise AuthError("bad key")

    monkeypatch.setattr(cli, "run_turn", boom)
    monkeypatch.setattr(cli, "make_llm", lambda key, provider, model=None: seen.setdefault("model", model) or object())
    monkeypatch.setattr(cli, "build_agent", lambda model: model)
    monkeypatch.setattr(cli, "resolve_credentials", lambda **kwargs: (None, "new-key"))
    monkeypatch.setattr(cli, "record", lambda trace: None)
    monkeypatch.setattr("builtins.input", lambda prompt="": "q")

    inputs = iter(["question", "/quit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    assert cli.serve(object(), model="gemini-custom") == 0
    assert seen["model"] == "gemini-custom"

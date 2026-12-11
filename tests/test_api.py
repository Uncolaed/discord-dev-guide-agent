"""The HTTP surface: shapes, streaming frames, locking, and failure reporting."""

import json
import threading

import pytest
from fastapi.testclient import TestClient

from agent import api


@pytest.fixture()
def client(monkeypatch):
    # A scripted model keeps these tests offline and deterministic.
    from langchain_core.messages import AIMessage
    from test_graph import ScriptedModel, call

    model = ScriptedModel(
        responses=[
            call("get_time", {"timezone": "UTC"}, "c1"),
            AIMessage("It is noon."),
        ]
    )

    monkeypatch.setattr(api, "warmup", lambda: 0.0)
    monkeypatch.setattr(api, "make_llm", lambda: model)
    monkeypatch.setattr(api, "record", lambda trace, path=None: None)
    monkeypatch.setattr(api, "_agent", None)
    monkeypatch.setattr(api, "_agent_error", None)
    api._locks.clear()
    return TestClient(api.app)


def test_health_reports_index_and_provider(client):
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["indexed_chunks"] > 0
    assert body["provider"] in {"groq", "gemini", "openai", None}


def test_ask_returns_json_with_the_trace_details(client):
    response = client.post("/ask", json={"question": "what time is it?"})
    assert response.status_code == 200
    body = response.json()
    assert body["answer"] == "It is noon."
    assert body["tool_calls"][0]["name"] == "get_time"
    assert body["thread_id"]


def test_ask_keeps_the_thread_id_the_caller_supplied(client):
    body = client.post("/ask", json={"question": "hi", "thread_id": "abc123"}).json()
    assert body["thread_id"] == "abc123"


def test_stream_emits_ssa_frames_in_order(client):
    with client.stream("POST", "/ask/stream", json={"question": "what time is it?"}) as response:
        assert response.headers["content-type"].startswith("text/event-stream")
        frames = [json.loads(line[6:]) for line in response.iter_lines() if line.startswith("data: ")]

    kinds = [frame["type"] for frame in frames]
    assert kinds[0] == "thread"
    assert "tool_call" in kinds and "tool_result" in kinds
    assert kinds[-1] == "done"
    text = "".join(frame.get("delta", "") for frame in frames if frame["type"] == "text")
    assert text.strip() == "It is noon."
    assert frames[-1]["tool_calls"] == ["get_time"]


def test_a_bad_question_is_rejected_before_the_model_runs(client):
    assert client.post("/ask", json={"question": ""}).status_code == 422
    assert client.post("/ask", json={"question": "x" * 501}).status_code == 422


def test_the_page_is_served(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "Discord docs agent" in response.text


def test_concurrent_requests_on_one_thread_are_serialised(client, monkeypatch):
    """Two turns on the same thread must not interleave into one checkpoint."""
    active = {"n": 0, "peak": 0}
    guard = threading.Lock()

    def slow_stream(*args, **kwargs):
        with guard:
            active["n"] += 1
            active["peak"] = max(active["peak"], active["n"])
        try:
            import time

            time.sleep(0.05)
            yield api.Done({"answer": "ok", "tool_calls": [], "latency_s": 0.0, "thread_id": "t"})
        finally:
            with guard:
                active["n"] -= 1

    monkeypatch.setattr(api, "stream_turn", slow_stream)

    threads = [threading.Thread(target=lambda: client.post("/ask", json={"question": "q", "thread_id": "same"})) for _ in range(3)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert active["peak"] == 1


def test_a_missing_key_reports_503_instead_of_crashing(monkeypatch):
    def no_key():
        raise RuntimeError("No API key found. Set one of GROQ_API_KEY...")

    monkeypatch.setattr(api, "make_llm", no_key)
    monkeypatch.setattr(api, "warmup", lambda: 0.0)
    monkeypatch.setattr(api, "_agent", None)
    monkeypatch.setattr(api, "_agent_error", None)

    client = TestClient(api.app, raise_server_exceptions=False)
    response = client.post("/ask", json={"question": "hi"})
    assert response.status_code == 503
    assert "API key" in response.json()["detail"]


def test_port_check_detects_an_occupied_port():
    import socket

    from agent.serve import port_is_free

    with socket.socket() as busy:
        busy.bind(("127.0.0.1", 0))
        busy.listen(1)
        port = busy.getsockname()[1]
        assert port_is_free("127.0.0.1", port) is False
    assert port_is_free("127.0.0.1", port) is True

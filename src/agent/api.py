"""HTTP surface for the agent (bonus 2).

Three endpoints over one process:

    POST /ask         JSON, for curl and grading
    POST /ask/stream  server-sent events, for the page in static/
    GET  /health      index count and provider

Two deliberate limits, both documented in the README: the checkpoint store is
in-memory, so this must run as a single worker; and `thread_id` selects a
conversation, it does not authenticate one. A per-thread lock keeps two requests
from interleaving into the same conversation.
"""

from __future__ import annotations

import json
import os
import threading
import uuid
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .graph import build_agent
from .llm import detect, make_llm
from .tools import _index, warmup
from .turn import Done, Text, ToolCall, ToolResult, record, stream_turn

WEB = Path(__file__).resolve().parents[2] / "web" / "dist"
MAX_QUESTION = 500

app = FastAPI(title="Discord docs agent", version="1.0.0")
_locks: dict[str, threading.Lock] = {}
_locks_guard = threading.Lock()
_agent = None
_agent_error: str | None = None


class Ask(BaseModel):
    question: str = Field(min_length=1, max_length=MAX_QUESTION)
    thread_id: str | None = None


def get_agent():
    """Build once, on first use, so a missing key fails the request and not the process."""
    global _agent, _agent_error
    if _agent is not None:
        return _agent
    try:
        warmup()
        _agent = build_agent(make_llm())
        _agent_error = None
    except Exception as error:
        _agent_error = f"{type(error).__name__}: {error}"
        raise HTTPException(status_code=503, detail=_agent_error) from error
    return _agent


def thread_lock(thread_id: str) -> threading.Lock:
    with _locks_guard:
        return _locks.setdefault(thread_id, threading.Lock())


if (WEB / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=WEB / "assets"), name="assets")


@app.get("/")
def page():
    index = WEB / "index.html"
    if not index.is_file():
        return JSONResponse(
            status_code=503,
            content={"detail": "the web app is not built: run `npm --prefix web install && npm --prefix web run build`"},
        )
    return FileResponse(index)


@app.get("/health")
def health():
    provider = detect()
    return {
        "status": "ok" if _agent or not _agent_error else "unavailable",
        "indexed_chunks": _index().count(),
        "provider": provider[0].name if provider else None,
        "model": os.getenv("LLM_MODEL") or (provider[0].model if provider else None),
        "error": _agent_error,
    }


@app.post("/ask")
def ask(request: Ask):
    thread_id = request.thread_id or uuid.uuid4().hex[:8]
    agent = get_agent()
    with thread_lock(thread_id):
        trace = {"answer": "", "tool_calls": [], "latency_s": 0.0}
        for event in stream_turn(agent, request.question, thread_id):
            if isinstance(event, Done):
                trace = event.trace
    record(trace)
    return {
        "thread_id": thread_id,
        "answer": trace["answer"],
        "tool_calls": [{"name": call["name"], "args": call["args"]} for call in trace["tool_calls"]],
        "latency_s": trace["latency_s"],
    }


@app.post("/ask/stream")
def ask_stream(request: Ask):
    thread_id = request.thread_id or uuid.uuid4().hex[:8]
    agent = get_agent()

    def frames():
        yield f"data: {json.dumps({'type': 'thread', 'thread_id': thread_id})}\n\n"
        with thread_lock(thread_id):
            try:
                for event in stream_turn(agent, request.question, thread_id):
                    if isinstance(event, Text):
                        payload = {"type": "text", "delta": event.delta}
                    elif isinstance(event, ToolCall):
                        payload = {"type": "tool_call", "name": event.name, "args": event.args}
                    elif isinstance(event, ToolResult):
                        payload = {
                            "type": "tool_result",
                            "name": event.name,
                            "chars": event.chars,
                            "seconds": event.seconds,
                        }
                    else:
                        record(event.trace)
                        payload = {
                            "type": "done",
                            "answer": event.trace["answer"],
                            "latency_s": event.trace["latency_s"],
                            "tool_calls": [call["name"] for call in event.trace["tool_calls"]],
                        }
                    yield f"data: {json.dumps(payload)}\n\n"
            except Exception as error:  # noqa: BLE001 - the client needs the reason, not a dropped socket
                from .errors import describe

                problem = describe(error)
                record({"thread_id": thread_id, "question": request.question, "error": problem.kind})
                yield f"data: {json.dumps({'type': 'error', 'kind': problem.kind, 'message': problem.message, 'fix': problem.fix})}\n\n"

    return StreamingResponse(
        frames(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )

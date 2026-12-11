"""One agent turn as a stream of events (bonus 2).

The CLI, the HTTP API and the demo script all drive the same graph and need the
same trace. This module owns that; each front-end owns only its rendering.
"""

from __future__ import annotations

import json
import os
import sys
import time
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from .graph import RECURSION_LIMIT

TRACE_PATH = Path(os.getenv("TRACE_PATH", "artifacts/traces/session.jsonl"))


@dataclass(frozen=True)
class Text:
    delta: str


@dataclass(frozen=True)
class ToolCall:
    name: str
    args: dict


@dataclass(frozen=True)
class ToolResult:
    name: str
    chars: int
    seconds: float


@dataclass(frozen=True)
class Done:
    trace: dict


Event = Text | ToolCall | ToolResult | Done


def text_of(content, *, strip: bool = True) -> str:
    """Gemini returns content as typed blocks (with an internal signature); flatten to text.

    Pass strip=False for streamed fragments: stripping each piece would delete the
    space that sits between "Linked" and "Roles".
    """
    if isinstance(content, str):
        text = content
    elif isinstance(content, list):
        text = "".join(
            part.get("text", "") for part in content if isinstance(part, dict) and part.get("type") == "text"
        )
    else:
        text = str(content)
    return text.strip() if strip else text


def record(trace: dict, path: Path | None = None) -> None:
    target = path or TRACE_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("a") as handle:
        handle.write(json.dumps(trace) + "\n")


def stream_turn(agent, question: str, thread: str) -> Iterator[Event]:
    """Drive the graph and yield what happens. No printing, no input, no global state."""
    started = time.perf_counter()
    tool_calls: list[dict] = []
    pending: dict[str, dict] = {}
    streamed: list[str] = []
    final = ""

    for mode, payload in agent.stream(
        {"messages": [HumanMessage(question)]},
        config={"configurable": {"thread_id": thread}, "recursion_limit": RECURSION_LIMIT},
        stream_mode=["messages", "updates"],
    ):
        if mode == "messages":
            chunk, meta = payload
            if meta.get("langgraph_node") != "agent":
                continue
            piece = text_of(chunk.content, strip=False)
            if piece:
                streamed.append(piece)
                yield Text(piece)
            continue

        for update in payload.values():
            for message in update.get("messages", []):
                if isinstance(message, AIMessage):
                    for call in message.tool_calls or []:
                        pending[call["id"]] = {
                            "name": call["name"],
                            "args": call["args"],
                            "at": time.perf_counter(),
                        }
                        yield ToolCall(call["name"], call["args"])
                    if message.content and not message.tool_calls:
                        final = text_of(message.content)
                elif isinstance(message, ToolMessage):
                    call = pending.pop(message.tool_call_id, {"name": "?", "args": {}, "at": started})
                    text = str(message.content)
                    seconds = round(time.perf_counter() - call.pop("at"), 2)
                    call.update(result_chars=len(text), result_preview=" ".join(text.split())[:200], tool_s=seconds)
                    tool_calls.append(call)
                    yield ToolResult(call["name"], call["result_chars"], seconds)

    yield Done(
        {
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "thread_id": thread,
            "question": question,
            "tool_calls": tool_calls,
            "answer": final or "".join(streamed),
            "latency_s": round(time.perf_counter() - started, 2),
        }
    )


def run_turn(agent, question: str, thread: str) -> dict:
    """Convenience for non-interactive callers: run the turn, return its trace."""
    trace = {}
    for event in stream_turn(agent, question, thread):
        if isinstance(event, Done):
            trace = event.trace
        elif isinstance(event, Text):
            sys.stdout.write(event.delta)
            sys.stdout.flush()
    if trace:
        print()
    return trace


__all__ = ["Done", "Event", "Text", "ToolCall", "ToolResult", "record", "run_turn", "stream_turn", "text_of"]

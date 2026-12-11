"""Terminal CLI: ask questions, keep a thread, write traces (M8/M9).

The API key comes from the environment, or is asked for once and optionally saved
to `.env`. Provider failures are translated into an actionable message so a bad
key, an empty balance or a rate limit never shows up as a stack trace.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import uuid
from pathlib import Path

from .errors import Problem, describe
from .graph import build_agent
from .llm import (
    BY_NAME,
    PROVIDERS,
    Provider,
    describe_options,
    detect,
    key_prefix_provider,
    make_llm,
    misconfiguration,
)
from .prompt import masked_input
from .tools import warmup
from .turn import Done, Text, ToolCall, ToolResult, record, stream_turn

ENV_PATH = Path(".env")
BANNER = "Discord docs agent. /new for a fresh thread, /quit to exit."


def resolve_credentials(force_prompt: bool = False, forced: Provider | None = None) -> tuple[Provider | None, str]:
    """Environment first, then ask. Never prints the key back.

    `force_prompt` is used after the provider rejects the current key: returning
    the same rejected value from the environment would loop forever.
    """
    if forced is not None:
        for variable in forced.key_env:
            if os.getenv(variable):
                return forced, os.environ[variable]
    elif not force_prompt:
        found = detect()
        if found:
            return found

    problem = misconfiguration()
    if problem:
        print(problem)
    if not sys.stdin.isatty():
        raise SystemExit("No API key found and no terminal to prompt on.\n" + describe_options())

    print("No API key found. A free key works:")
    print(describe_options())
    try:
        key = masked_input("Paste a key (shown as *), or Ctrl-D to quit: ").strip()
        if not key:
            raise SystemExit("No key entered; nothing to do.")
        provider = key_prefix_provider(key) or forced
        if forced and provider is not forced:
            print(f"  note: that looks like a {provider.name} key, so it is saved as {provider.key_env[0]}")
        variable = provider.key_env[0] if provider else "LLM_API_KEY"
        save = input(f"Save it to .env as {variable}? [y/N] ").strip().lower() == "y"
    except (EOFError, KeyboardInterrupt):
        raise SystemExit("\nNo key entered; nothing to do.") from None

    if provider is None:
        print("Unrecognised key prefix; set LLM_BASE_URL and LLM_MODEL for a custom endpoint.")
    if save:
        with ENV_PATH.open("a") as handle:
            handle.write(f"\n{variable}={key}\n")
        os.environ[variable] = key
        print(f"Saved to {ENV_PATH} (gitignored).")
    return provider, key


def run_turn(agent, question: str, thread: str) -> dict:
    """Render a turn's events, then return its trace."""
    trace: dict = {}
    printed = False
    for event in stream_turn(agent, question, thread):
        if isinstance(event, Text):
            printed = True
            sys.stdout.write(event.delta)
            sys.stdout.flush()
        elif isinstance(event, ToolCall):
            if printed:
                print()
                printed = False
            print(f"  -> {event.name}({json.dumps(event.args, ensure_ascii=False)})")
        elif isinstance(event, ToolResult):
            print(f"  <- {event.name}: {event.chars} chars in {event.seconds}s")
        elif isinstance(event, Done):
            trace = event.trace
    if printed:
        print()
    return trace


def report(problem: Problem) -> None:
    print(f"\n[error: {problem.kind}] {problem.message}")
    print(f"  fix: {problem.fix}")


def serve(agent, model: str | None = None) -> int:
    print("Loading the embedding model and index...", end=" ", flush=True)
    print(f"ready in {warmup():.1f}s")

    thread = uuid.uuid4().hex[:8]
    print(f"{BANNER}\n[thread {thread}]")

    while True:
        try:
            question = input("\n> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if not question:
            continue
        if question in {"/quit", "/exit"}:
            return 0
        if question == "/new":
            thread = uuid.uuid4().hex[:8]
            print(f"[thread {thread}]")
            continue

        try:
            trace = run_turn(agent, question, thread)
        except KeyboardInterrupt:
            # Ctrl-C while the provider is thinking must not kill the session:
            # the background request is abandoned, the shell comes back.
            print("\n[interrupted] nothing was recorded")
            continue
        except Exception as error:  # noqa: BLE001 - every failure becomes advice + a trace line
            problem = describe(error)
            report(problem)
            record({
                "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                "thread_id": thread,
                "question": question,
                "error": problem.kind,
                "message": problem.message,
            })
            if problem.needs_new_key:
                try:
                    provider, key = resolve_credentials(force_prompt=True)
                except SystemExit:
                    return 1
                agent = build_agent(make_llm(key, provider, model=model))
            continue

        record(trace)
        if not trace["answer"]:
            print("(no answer returned)")
        print(f"({trace['latency_s']}s, {len(trace['tool_calls'])} tool call(s))")


def parse_args(argv: list[str]):
    parser = argparse.ArgumentParser(description="Discord docs agent")
    parser.add_argument("--provider", choices=[p.name for p in PROVIDERS], help="force a provider")
    parser.add_argument("--model", help="override the model name for this run")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    from dotenv import load_dotenv

    load_dotenv()
    args = parse_args(sys.argv[1:] if argv is None else argv)
    try:
        provider, key = resolve_credentials(forced=BY_NAME.get(args.provider) if args.provider else None)
        agent = build_agent(make_llm(key, provider, model=args.model))
    except RuntimeError as error:  # configuration problems get a message, not a traceback
        print(f"\n[error] {error}")
        return 1
    return serve(agent, model=args.model)


if __name__ == "__main__":
    sys.exit(main())

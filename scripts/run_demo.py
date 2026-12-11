"""Run the five quiz scenarios end to end and record what actually happened (M9).

Every turn is written to `artifacts/traces/demo.jsonl`; `artifacts/demo_run.md`
is the readable version. Nothing here is illustrative: if a turn fails, the
failure is recorded too.
"""

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from agent.cli import run_turn
from agent.graph import build_agent
from agent.llm import make_llm

TRACES = ROOT / "artifacts" / "traces" / "demo.jsonl"
REPORT = ROOT / "artifacts" / "demo_run.md"

# (thread, label, question) - the two "both tools" turns share one thread.
SCENARIOS = [
    ("docs-csp", "Docs only", "My embedded web app inside Discord gets blocked by the browser's Content Security Policy whenever it tries to fetch data from my external backend API. Why is this happening and how do I fix it?"),
    ("docs-gateway", "Docs only", "What is the Gateway Close Event code for Invalid Shard, and can you reconnect?"),
    ("time", "Time only", "What's today's date?"),
    ("linked-roles", "Both tools, turn 1", "What are Linked Roles in Discord?"),
    ("linked-roles", "Both tools, turn 2", "Give me the .env variables needed for that tutorial, with a comment header containing today's date."),
    ("greeting", "No tool", "Hi, what can you help me with?"),
]


def main() -> None:
    agent = build_agent(make_llm())
    TRACES.parent.mkdir(parents=True, exist_ok=True)
    TRACES.unlink(missing_ok=True)

    sections = ["# Demo run", "", f"Provider: `{type(make_llm()).__name__}`. Generated {time.strftime('%Y-%m-%d %H:%M:%S')}.", ""]
    summary = []

    for thread, label, question in SCENARIOS:
        print(f"\n=== {label}: {question}")
        try:
            trace = run_turn(agent, question, thread)
        except Exception as error:  # noqa: BLE001 - record the failure, do not hide it
            trace = {
                "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                "thread_id": thread,
                "question": question,
                "tool_calls": [],
                "answer": "",
                "error": f"{type(error).__name__}: {error}",
                "latency_s": 0,
            }

        with TRACES.open("a") as handle:
            handle.write(json.dumps(trace) + "\n")

        tools = [call["name"] for call in trace["tool_calls"]]
        summary.append((label, trace["thread_id"], tools, trace["latency_s"]))
        sections += [
            f"## {label}",
            "",
            f"**Q:** {question}",
            "",
            f"**Tools:** {', '.join(f'`{name}`' for name in tools) if tools else '_none_'}  ",
            f"**Latency:** {trace['latency_s']}s  ",
            f"**Thread:** `{trace['thread_id']}`",
            "",
            "**A:**",
            "",
            trace["answer"] or f"_failed: {trace.get('error')}_",
            "",
        ]

    sections += [
        "## Summary",
        "",
        "| Scenario | Thread | Tools called | Latency |",
        "| --- | --- | --- | ---: |",
    ]
    for label, thread, tools, latency in summary:
        sections.append(f"| {label} | `{thread}` | {', '.join(tools) or '—'} | {latency}s |")

    REPORT.write_text("\n".join(sections) + "\n")
    print("\n".join(f"{label:20} {', '.join(tools) or '-':45} {latency}s" for label, _, tools, latency in summary))
    print(f"\nwrote {TRACES.relative_to(ROOT)} and {REPORT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()

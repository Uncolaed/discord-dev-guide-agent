"""Measure where a turn's wall-clock time goes (documented in docs/performance.md).

Measures the things we can control: import cost, embedder cold start, warm
retrieval, and provider latency for identical calls. Needs a provider key.
"""

import statistics
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

PROBES = ["What are Linked Roles?", "How do URL mappings work?", "What is the CSP sandbox?"]
CALLS = 5


def import_cost(module: str) -> float:
    started = time.perf_counter()
    subprocess.run([sys.executable, "-c", f"import {module}"], capture_output=True, cwd=ROOT, check=False)
    return time.perf_counter() - started


def main() -> None:
    from agent.llm import make_llm
    from agent.tools import search_discord_docs

    rows: list[tuple[str, str]] = []

    for module in ("chromadb", "sentence_transformers", "agent.cli"):
        rows.append((f"import {module}", f"{import_cost(module):.2f}s"))

    started = time.perf_counter()
    search_discord_docs(PROBES[0])
    rows.append(("first search (loads the embedding model)", f"{time.perf_counter() - started:.2f}s"))

    warm = []
    for probe in PROBES:
        started = time.perf_counter()
        search_discord_docs(probe)
        warm.append(time.perf_counter() - started)
    rows.append((f"search, warm (n={len(warm)})", f"{statistics.median(warm):.3f}s median"))

    llm = make_llm()
    timings = []
    for index in range(CALLS):
        started = time.perf_counter()
        try:
            llm.invoke("What is a Linked Role? One sentence.")
        except Exception as error:  # noqa: BLE001 - a rate limit is itself a measurement
            rows.append((f"provider call {index + 1}", f"failed: {type(error).__name__}"))
            continue
        timings.append(time.perf_counter() - started)
        rows.append((f"provider call {index + 1}", f"{timings[-1]:.2f}s"))

    if timings:
        rows.append(("provider, warm median", f"{statistics.median(timings[1:] or timings):.2f}s"))

    width = max(len(label) for label, _ in rows)
    print(f"\n| {'Step'.ljust(width)} | Time |")
    print(f"| {'-' * width} | ---: |")
    for label, value in rows:
        print(f"| {label.ljust(width)} | {value} |")


if __name__ == "__main__":
    main()

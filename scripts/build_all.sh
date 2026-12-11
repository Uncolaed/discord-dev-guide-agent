#!/usr/bin/env bash
# Build everything the agent needs, in order. Safe to re-run.
set -euo pipefail
cd "$(dirname "$0")/.."

PYTHON=".venv/bin/python"
if [ ! -x "$PYTHON" ]; then
  echo "No virtualenv. Run: uv venv -p 3.11 && uv sync" >&2
  exit 1
fi

if [ ! -d data/discord-api-docs ]; then
  echo "== corpus =="
  git clone --depth 1 https://github.com/discord/discord-api-docs.git data/discord-api-docs
fi

echo "== manifest =="        && "$PYTHON" scripts/build_manifest.py
echo "== clean =="           && "$PYTHON" scripts/clean_report.py
echo "== chunks =="          && "$PYTHON" scripts/chunk_report.py
echo "== embeddings =="      && "$PYTHON" scripts/embed_check.py
echo "== index =="           && "$PYTHON" scripts/build_index.py
echo "== samples =="         && "$PYTHON" scripts/retrieval_samples.py

echo
echo "Ready. Run ./ask"

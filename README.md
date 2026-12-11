# Discord Activities and Tutorials guide agent

**Status: implemented, measured and traced.** A LangGraph agent that answers developer questions about Discord Activities and the official Discord tutorials from the real documentation, with a citation for every claim.

[![Demo: asking the agent a question and getting a cited answer](docs/media/demo.gif)](docs/media/demo.mp4)

*14 seconds of the real app — question, tool call, cited answer. [Full demo, 2:18](docs/media/demo.mp4).*

```bash
./ask
```

That is the whole entry point. It loads the embedding model, opens the index, and answers with streaming text and a source path per claim.

| | |
| --- | --- |
| Corpus | `discord/discord-api-docs` @ `6f72f0333fc7`, 20 files, 312 MB shallow clone |
| Index | 303 chunks, 384-dim normalized vectors, Chroma cosine |
| Agent | `START → agent ⇄ tools → END`, two tools, thread memory |
| Traces | [`artifacts/traces/demo.jsonl`](artifacts/traces/demo.jsonl), readable in [`artifacts/demo_run.md`](artifacts/demo_run.md) |
| Tests | 97, covering parsing, chunking, storage, tools, routing, providers and the CLI |

## What it does

Two tools, exactly as the assignment specifies:

- **`search_discord_docs(query, k=5)`** — semantic search over the Activities guides and tutorials.
- **`get_time(timezone="UTC")`** — current date and time for an IANA zone.
- **`get_discord_status()`** — live platform status from discordstatus.com (bonus 3). It reports `source` and `live: true`, and the prompt forbids using it to answer a documentation question.

The model decides which to call. A docs question searches; a date question asks the clock; a follow-up like *"the `.env` variables for that tutorial"* uses thread memory and calls both; a greeting calls neither.

## Quick start

Requires Python 3.11 and [uv](https://docs.astral.sh/uv/).

```bash
uv venv -p 3.11 && uv sync
scripts/build_all.sh          # corpus, manifest, chunks, embeddings, index
./ask
```

`build_all.sh` is safe to re-run. A key is asked for on first use (hidden, echoed as `*`) and can be saved to `.env`. Free keys: [Gemini](https://aistudio.google.com/apikey) or [Groq](https://console.groq.com/keys).

```bash
./ask --provider groq            # force a provider for this run
./ask --model gemini-3.5-flash   # force a model
```

Or serve it over HTTP (bonus 2), with a React front end:

```bash
./api                             # http://127.0.0.1:8000
curl -s -X POST localhost:8000/ask \
  -H 'Content-Type: application/json' \
  -d '{"question":"Is Discord down right now?"}'
```

`./api` prompts for a key if none is configured, exactly like `./ask`. The built
front end is committed, so Node is only needed to change it:

```bash
npm --prefix web install
npm --prefix web run dev      # Vite on :5173, proxying /ask to :8000
npm --prefix web run build    # rebuild web/dist
npm --prefix web run check    # render the built bundle in jsdom
```

In the session: `/new` starts a clean thread, `/quit` exits, Ctrl-C abandons the current turn without ending the session.

### On Windows

The same steps, with the batch launchers that ship alongside the shell ones:

```bat
uv venv -p 3.11 & uv sync
scripts\build_all.bat
ask.bat
```

`api.bat` serves the web app instead. The only behavioural difference is the key prompt: Windows has no `termios`, so it reads keys through `msvcrt` and still echoes `*`; a piped stdin falls back to `getpass` on both platforms.

`uvicorn` must run as a single process on every platform — the conversation store is in memory.

## Design decisions

Each choice below names the alternative it beat and the evidence for it. Nothing here is a default that nobody checked.

### Corpus scope — and the one deliberate deviation

The quiz mandates `developers/activities/**/*.mdx` and `developers/tutorials/*.mdx`. That is 18 files.

**The mandated corpus cannot answer the Invalid Shard question.** "Invalid Shard" appears nowhere in it; the string and its numeric code live in `developers/events/gateway.mdx` and `developers/topics/opcodes-and-status-codes.mdx`. Those two files are indexed **and tagged `source: supplementary`**, and the deviation is stated here rather than hidden. Measured cost of removing them: hit@10 falls 0.89 → 0.67, i.e. that question becomes unanswerable. Every chunk carries the tag, so the primary corpus can be filtered back out.

Rejected: silently widening the corpus (dishonest), or abstaining on a listed sample question (loses marks for no gain).

### Cleaning — remove syntax, never evidence

`src/ingest/mdx.py`, 11 tests, [`artifacts/cleaning_report.md`](artifacts/cleaning_report.md).

| Removed | Why |
| --- | --- |
| YAML frontmatter | `title`/`description` become metadata; embedding them as body text adds boilerplate to every chunk |
| `import … from '/snippets/…'` | Pure build syntax, no meaning |
| JSX wrapper tags | Presentation; the children are the content |
| Relative link URLs | The anchor text already names the target; the URL is ~17 wasted tokens per link (156 of them on one page) |
| Markdown image syntax → `[image: alt]` | Alt text keeps the meaning; `src` is recorded for the deferred CLIP bonus |

Kept verbatim: fenced code, inline code, headings, and every warning sentence. Absolute URLs stay inline — in tutorials the URL *is* the instruction ("open the dashboard at https://…").

**Inline code is protected before tag stripping**, so `` `<DISCORD_CLIENT_ID>` `` and prose like `<your client id>` survive. Without that, the cleaner eats the very identifiers the answer needs.

Result: 319,733 → 287,699 characters over 20 files, 46 images and 412 links recorded.

### Chunking — structure first, then size

`src/ingest/chunk.py`, [`artifacts/chunking_report.md`](artifacts/chunking_report.md).

1. **Sections come from the heading stack.** A chunk never spans two topics, and every chunk knows its ancestry (`Title > Section > Subsection`).
2. **Siblings under one parent merge until 200 tokens.** Without this the median chunk was **24 tokens** — a lone "### Step 3 / Click Continue" retrieves badly and loses its neighbours.
3. **Oversized sections split on blocks → lines → sentences → tokens**, and the parts are *re-packed* to fill the budget. Emitting each sentence separately produced 20-word chunks for any long paragraph.
4. **60-token overlap, line-aligned and fence-balanced.** Overlap that starts mid-code-block strands the opening ` ``` ` in the previous chunk.
5. **400-token cap**, counted with the embedding model's own tokenizer (512 limit).

| | Chunks | Mean | Median | Max | Over 400 | Broken fences |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Heading-aware | 303 | 219 | 219 | 398 | 0 | 0 |
| Fixed-size baseline | 191 | 377 | 402 | 405 | 160 | 0 |

The baseline is simpler and denser, but 160 of its 191 chunks exceed the budget (decoding a 400-token window re-tokenizes larger) and it cannot say which heading a passage came from.

**Stable IDs** are a hash of path + heading path + text, so a re-ingest replaces stale chunks instead of duplicating them. The one rebuild after a chunking change deleted 29 stale rows.

### Embeddings — small, asymmetric, normalized

`BAAI/bge-small-en-v1.5`, 384 dimensions, [`artifacts/embedding_report.md`](artifacts/embedding_report.md).

- **Small and pretrained.** 303 chunks embed in 1.6 s on the GPU and occupy 0.47 MB. There is no training data of our own, so a pretrained retrieval model is the only sound option.
- **Asymmetric encoding.** Documents are embedded raw; queries get BGE's instruction prefix. That is how the model was trained, and skipping it costs recall.
- **L2-normalized**, so cosine and inner product rank identically and Chroma's cosine space means what it says.
- **No truncation** — measured, not assumed: the longest chunk is 398 of 512 tokens.

Beats `all-MiniLM-L6-v2` at every k (below), so the choice is measured.

### Vector database — Chroma, cosine, persistent

`src/ingest/store.py`.

**Cosine** because normalized embeddings carry direction, not magnitude. Chroma returns a **distance** (0 = identical), and both the tool payload and the README say so — a model reading bare numbers will otherwise rank them backwards.

Rejected: FAISS (no metadata filtering or persistence without extra code), pgvector (a Postgres server for 303 vectors).

Persistence is verified by reopening with a second client and self-querying a stored vector (distance `0.000000`, same ID).

### Retrieval depth — k=5, and no similarity threshold

Measured on 9 labelled queries plus a negative control ([`artifacts/retrieval_eval.md`](artifacts/retrieval_eval.md)):

| Model | Sources | hit@3 | hit@5 | hit@10 | MRR |
| --- | --- | ---: | ---: | ---: | ---: |
| bge-small | all | 0.67 | 0.78 | **0.89** | 0.63 |
| bge-small | primary only | 0.56 | 0.67 | 0.67 | 0.51 |
| MiniLM | all | 0.44 | 0.56 | 0.78 | 0.45 |

`k=10` finds one more answer (a reference-table row at rank 10) but doubles the retrieved text — 10.6 K vs 5.8 K characters for the CSP query — and every turn pays for it. **Default 5**; `k` is a tool argument, so the caller can raise it.

**No similarity threshold.** The negative control ("What is the capital of France?") peaks at cosine 0.44 on bge and 0.19 on MiniLM — the same question, wildly different scales. Any fixed cut-off would be calibrated to one model and wrong for the other, so the agent is instructed to judge evidence by distance in the prompt instead.

Known weakness, documented rather than hidden: exact-value lookups against reference tables ("which close code means the session is no longer valid") put the right row 10th.

### Agent topology — explicit graph, bounded

`src/agent/graph.py`, drawn from the compiled graph to [`artifacts/graph.png`](artifacts/graph.png).

```mermaid
graph TD;
  __start__([start]):::first
  agent(agent)
  tools("tools<br/>search_discord_docs, get_time")
  __end__([end]):::last
  __start__ --> agent;
  agent -.-> __end__;
  agent -.-> tools;
  tools --> agent;
```

Rejected: a higher-level "agent" wrapper. The explicit graph is what makes the required diagram and the traces possible — routing is ours, not a library's.

`ToolNode(handle_tool_errors=True)` turns a tool failure into a message the model can read. `RECURSION_LIMIT = 12` bounds a runaway loop; a test asserts a looping model raises `GraphRecursionError` before it can spin forever.

### Tool contracts — dicts, and errors returned not raised

`src/agent/tools.py`. Both tools return plain dicts so the model reads structure, not prose, and tests assert on fields.

Failures are **returned** (`{"error": …}`), never raised: a model can correct a bad timezone; an exception ends the turn. The search payload also declares `metric: cosine_distance` and `ranking: lower_is_better`, so the ranking direction cannot be misread.

An **empty index returns an error naming the build script**, because a fresh clone otherwise looks like "the docs don't say" rather than "you skipped a step".

### Providers — three, auto-detected, failures classified

`src/agent/llm.py`.

| Provider | Key | Default model | Why |
| --- | --- | --- | --- |
| Groq | `GROQ_API_KEY` (`gsk_`) | `llama-3.3-70b-versatile` | free tier, fast |
| Gemini | `GEMINI_API_KEY` (`AIza`/`AQ.`) | `gemini-3.5-flash-lite` | free tier |
| OpenAI | `OPENAI_API_KEY` (`sk-`) | `gpt-4o-mini` | paid fallback |

Provider is chosen by whichever key is set, or by a pasted key's prefix. `--provider`/`--model` override per run; `LLM_BASE_URL` + `LLM_API_KEY` reach any other compatible endpoint.

**Gemini uses its native SDK, not the compatible endpoint.** The compatible endpoint drops the `thought_signature` Gemini 3 requires on function calls, so *every* tool round trip fails with `400`. Found by running it, not by reading docs. `gemini-2.5-flash` is retired for new accounts and `gemini-3.5-flash` was quota-blocked while flash-lite answered in 1.3 s, hence the default.

**Retries are capped at 2.** The SDK default of 6 with backoff turned a 429 into a three-minute apparent hang.

**Failures are classified from the status *and* the body** (`src/agent/errors.py`): a 429 can mean slow down, free tier exhausted, or no credits — three different fixes. Gemini reports a bad key as `400`, so auth is detected from the body, and Google's SDK omits `status_code`, so 429 is parsed from the message. A rejected key re-prompts instead of retrying the same value.

### HTTP API — same engine, different front end

`src/agent/api.py` and the React app in `web/`.

Four routes: `POST /ask` (JSON), `POST /ask/stream` (server-sent events), `GET /health`, `GET /`.

- **SSE, not WebSocket.** The stream is one-directional; `text/event-stream` needs no connection lifecycle and `curl` can read it.
- **Sync `def` endpoints.** `agent.stream` blocks, so FastAPI runs it in its threadpool instead of stalling an event loop.
- **One worker.** The checkpointer is in memory, so `--workers 2` would split thread memory and the lock.
- **A lock per `thread_id`**, because two turns writing to one checkpoint interleave. Tested.
- **The agent is built on first request**, so a missing key returns `503` with the reason instead of failing at import.

The front end mirrors the truncore stack: **React 19.3.1, Tailwind v4, Radix, lucide icons, sonner**, and the same design tokens — light surface, blue `oklch(50% .2 263)` primary, IBM Plex Sans, `0.625rem` radius. Messages render streamed deltas, tool chips show arguments on hover and their cost when they return.

`npm --prefix web run check` renders the built bundle in jsdom and asserts the page mounts, which is the difference between "the server returns 200" and "the app works".

### Streaming — the perceived-latency fix

The agent streams tokens (`stream_mode=["messages","updates"]`) and prints text as it arrives. Measured: first token at **0.60 s** on a large prompt, while a full turn is 2–18 s. Without streaming the user waits for the tail and experiences a frozen terminal. Tool calls still print as they happen, with their own elapsed time.

### Memory — `MessagesState` + `InMemorySaver`

`thread_id` selects a conversation; `/new` starts another. Same thread accumulates history, distinct threads stay isolated, both tested. Checkpoints vanish on restart — acceptable for a single-user CLI. **A `thread_id` is a selector, not authentication**; anything multi-user needs its own ownership check.

## Traces

Every turn appends one JSON line to `artifacts/traces/` with the question, each tool call and its arguments, result size, answer and latency. Failures are recorded too. Reproduce all six scenarios with `scripts/run_demo.py`.

| Scenario | Thread | Tools called | Latency |
| --- | --- | --- | ---: |
| Docs only — CSP | `docs-csp` | `search_discord_docs` | 10.1 s |
| Docs only — Invalid Shard | `docs-gateway` | `search_discord_docs` | 8.2 s |
| Time only | `time` | `get_time` | 1.1 s |
| Both tools, turn 1 | `linked-roles` | `search_discord_docs` | 12.2 s |
| Both tools, turn 2 | `linked-roles` | `get_time`, `search_discord_docs` | 11.4 s |
| No tool | `greeting` | none | 0.9 s |

Latency varies by provider load, not by scenario: an earlier identical run gave 2.8 s for Invalid Shard and 18.6 s for the time-only turn.

What the traces show:

- **Invalid Shard:** code **4010**, reconnect `false`, cited to `opcodes-and-status-codes.mdx` — answerable only because the supplementary files are indexed.
- **CSP:** names the Discord proxy as the cause, then prescribes URL mappings and a relative `fetch('/api/data')`.
- **Both tools:** turn 2 resolves "that tutorial" from thread memory, calls `get_time` **and** the search tool, and returns the five `.env` variables under a `# 2026-12-10` header with placeholder secrets.
- **No tool:** no call, plain capability answer.

## Performance

Measured with `scripts/latency_report.py`; full breakdown in [`docs/performance.md`](docs/performance.md).

| Step | Time |
| --- | ---: |
| first search (loads the embedding model) | 3.74 s |
| search, warm | **0.005 s** |
| provider calls, identical prompts | **0.52 – 16.59 s** |
| provider, warm median | 6.57 s |

Retrieval is not the bottleneck. A docs turn makes 2–3 provider calls, so a 16 s turn is the provider, not the pipeline. A time-only question once took 18.6 s while calling nothing but `get_time` — free-tier variance dominates everything the code does.

Already applied: streaming, a warm start at launch (first search 3.9 s → 0.19 s), and `k=5`.

## Limitations

- **Free-tier latency is unpredictable** (0.5–16.6 s per call). A paid key removes it; nothing in the code can.
- **Reference-table lookups are weak** — exact codes and IDs rank poorly against prose chunks.
- **The one-search prompt is advisory.** It complied in this run and in isolation, and double-searched in the run before; it is a prompt, not a budget.
- **Follow-ups need rewriting.** "The `.env` variables for that tutorial" ranks the right chunk 68th standalone, 5th once it names Linked Roles. The agent does this with thread context; the retrieval evaluation measures the standalone form too.
- **In-memory checkpoints** do not survive a restart.
- **Bonus 1 (CLIP image retrieval) was not attempted.** The cleaner already records image alt text, source and line for it, but images never reach the index, so nothing claims otherwise.
- **Bonus 2 (FastAPI app)** and **bonus 3 (live status tool)** are implemented and tested. Streamlit was rejected in favour of an HTTP API that `curl` can hit.

## Project structure

```
src/ingest/     build time:  mdx.py (clean) → chunk.py → embed.py → store.py
src/agent/      run time:    llm.py · tools.py · graph.py · turn.py · cli.py · api.py · errors.py · prompt.py
web/            React 19 + Tailwind v4 + Radix UI, built to web/dist
ask, api        POSIX launchers; ask.bat, api.bat are the Windows equivalents
scripts/        build_all.sh, one report per stage, run_demo.py, latency_report.py
evaluation/     labelled queries with gold passages
tests/          97 tests, including a real pty test for the key prompt
artifacts/      generated evidence: reports, graph, traces
docs/           assignment PDF, background notes, performance
docs/media/     demo.gif (preview) and demo.mp4 (2:18, compressed from 102 MB to 4 MB)
```

The split is deliberate: `ingest/` runs when the docs change, `agent/` runs per question. Neither imports the other's heavy dependencies at module import time — the embedding model is loaded only when a search happens, or at startup through `warmup()`.

## Tests

```bash
.venv/bin/python -m pytest -q     # 97 passed
timeout 60 uvx ruff check src scripts tests   # clean
```

Coverage worth naming: heading/code-fence integrity, budget and overlap invariants, stable IDs, index restart and idempotent re-ingest, timezone DST and midnight rollover, graph routing for all four cases with a scripted model, recursion-limit termination, provider failure classification, and the masked key prompt through a real pty.

## Deliverables

| # | Deliverable | Where |
| --- | --- | --- |
| 1 | Chunking method and why | [Chunking](#chunking--structure-first-then-size) |
| 2 | Cleaning and why | [Cleaning](#cleaning--remove-syntax-never-evidence) |
| 3 | Embedding model | [Embeddings](#embeddings--small-asymmetric-normalized) |
| 4 | Vector DB and metric | [Vector database](#vector-database--chroma-cosine-persistent) |
| 5 | Sample questions with retrieved context | [`artifacts/retrieval_samples.md`](artifacts/retrieval_samples.md) |
| 6 | LangGraph agent and graph picture | [Agent](#agent-topology--explicit-graph-bounded), [`artifacts/graph.png`](artifacts/graph.png) |
| 7 | Execution traces | [`artifacts/traces/demo.jsonl`](artifacts/traces/demo.jsonl), [`artifacts/demo_run.md`](artifacts/demo_run.md) |
| B2 | FastAPI app | [HTTP API](#http-api--same-engine-different-front-end), `./api` |
| B3 | Live status tool | [Tools](#what-it-does), `src/agent/tools.py` |

The assignment itself is kept as [docs/requirements/lab12-quiz.pdf](docs/requirements/lab12-quiz.pdf); [docs/knowledge/](docs/knowledge/INDEX.md) has optional background reading; [docs/performance.md](docs/performance.md) has the latency analysis.

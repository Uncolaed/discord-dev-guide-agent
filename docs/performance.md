# Performance

**Measured:** 2026-12-10, Gemini `gemini-3.5-flash-lite` on the free tier, RTX 5070 Ti Laptop, one run.
**Reproduce:** `GEMINI_API_KEY=... .venv/bin/python scripts/latency_report.py`

The numbers below are from that script. Small sample; provider timings vary run to run.

| Step | Time |
| --- | ---: |
| import `chromadb` | 0.32 s |
| import `sentence_transformers` | 2.80 s |
| import `agent.cli` | 0.01 s |
| first search (loads the embedding model) | **3.74 s** |
| search, warm (n=3) | **0.005 s** median |
| provider call 1 | 5.89 s |
| provider call 2 | 2.85 s |
| provider call 3 | 0.52 s |
| provider call 4 | 16.59 s |
| provider call 5 | 10.28 s |
| provider, warm median | **6.57 s** |

## What this says

**Retrieval is not the problem.** After the model loads, a query embed plus a Chroma search over 300 chunks is **5 ms**. The embedding model load is a one-time **3.7 s** at the start of a session, not per question.

**The provider dominates, and it is unpredictable.** The same call, same prompt, ranged **0.52 s to 16.59 s** in one run. Earlier ad-hoc runs of five identical calls gave 11.8 s, 4.3 s, 2.5 s, 0.6 s in that order, and with retries disabled 4.8 s, 0.6 s, 7.3 s. That pattern — fast once warm, then suddenly slow again — is free-tier throttling, not our code.

**A docs turn costs 2–3 provider calls.** The agent calls the model, runs the search, then calls the model again with the retrieved passages. When it re-searches (the CSP question did), that is 3 calls. Three throttled calls at ~6 s each is the 18 s turn.

**Retries made it worse before they made it better.** The SDK's default retries a 429 with backoff six times, which turned a rate limit into a multi-minute apparent hang. Retries are now capped at 2.

## Why it feels slower than a realtime agent

A separate local project (a Minecraft companion bot) using the same key answers in the sub-second range. It is not doing the same thing:

| | This agent | Realtime voice bot |
| --- | --- | --- |
| Transport | one HTTPS request per call | one WebSocket for the session |
| API | `generateContent` | Live API (`BidiGenerateContent`) |
| Output | text, complete response | audio, streamed frame by frame |
| Latency measured | total, until done | time to first output |
| Payload per turn | 10–19 K chars of retrieved docs | system prompt + one line of world state |
| Tool results | whole passages | coordinates, a few words |
| Retrieval | yes, 300 chunks | none |

Four differences, in order of impact:

1. **It streams.** Measured here: a 19 K-character prompt took **0.60 s to first token** and 0.69 s total. We wait for the whole answer before printing anything, so the user experiences the tail, not the head.
2. **It holds the connection open**, so every turn is warm. We pay Google's cold start on the first call of every process.
3. **Its payloads are tiny.** No RAG means far less to prefill and less to generate.
4. **Realtime models are served by a different stack** with their own quota, which is why the same key behaves differently there.

None of this is a defect in our retrieval: the search returns the right passage in 5 ms. It is a latency-perception problem.

## After the changes

Measured on a second run of all six quiz scenarios, same free tier:

| Scenario | Before | After |
| --- | ---: | ---: |
| Docs only (Invalid Shard) | 8.8 s | **2.8 s** |
| Both tools, turn 2 | 9.4 s | **5.3 s** |
| No tool (greeting) | 6.4 s | **3.9 s** |
| Docs only (CSP) | 18.2 s | 16.8 s |
| Time only | 5.0 s | **18.6 s** |

Streaming, the warm start and `k=5` all landed, yet two turns got *slower*. The
time-only turn makes a single `get_time` call and still took 18.6 s: that is the
provider, not us. It is the strongest evidence in this document that free-tier
variance dominates everything the code does.

The prompt now asks for one search per question. It complied in isolation and in
the latest full run (one search, 10.1 s), and double-searched in the run before.
Treat that instruction as advisory — a hard budget belongs in code if it ever
matters more than recall.

## What changed and what it bought

| Change | Status | Measured effect |
| --- | --- | --- |
| Stream tokens | done | first text ~0.6 s instead of after the whole answer |
| Warm embedder at startup | done | first search 3.9 s → 0.19 s |
| Per-call elapsed time on tool lines | done | silence is now attributable |
| `k=5` | done | retrieved text 10.6 K → 5.8 K chars |
| One search per question | prompt only | honoured in isolation, not reliably |
| `--provider` / `--model` flags | done | provider switch without editing `.env` |

## What to change next

| Change | Expected effect | Cost |
| --- | --- | --- |
| Stream tokens to the terminal | **done**: first text at ~0.6 s instead of after 6–18 s | moderate; the CLI renders model deltas, and traces still record the final answer |
| Load the embedding model at startup | **done**: first search 3.9 s → 0.19 s | small |
| `k=5` instead of `k=10` | **done**: retrieved text halved (10.6 K → 5.8 K chars on the CSP query); hit@5 0.78 vs hit@10 0.89, so one labelled answer is lost | one constant |
| Truncate chunk text in tool results | less prefill; but risks dropping the sentence that answers | needs measurement |
| Paid tier or a different provider | removes throttling and the variance entirely | money |

Streaming is the highest-leverage change and the only one that affects perceived latency by an order of magnitude.

## Known limits of this document

- One run each; provider latency is noisy by nature, which is itself the finding.
- Timings are for the free tier. A paid key would remove the throttling rows.
- The comparison project was inspected for transport and configuration only; its numbers are its own (`[LATENCY] First model output`, measured on a different machine).

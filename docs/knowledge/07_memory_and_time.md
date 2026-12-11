# Memory and time

**Purpose:** Checkpointing, contextual query rewriting, context budgets, and timezone-aware time.  
**Relevant concepts:** memory and time.  
**Read when:** working on M7–M9; use only the relevant section.  
**Related milestones:** M7–M9.  

> Background notes on the concepts this project uses. Current requirements and decisions live in the README.

## 13. Stage 8 — conversational memory, checkpointing, and time

**Learning status:** Stage 8 material covered. This completes v0.5's design record; checkpoint backend, timezone policy, provider, and implementation remain open.

### Scientific foundations and mathematical model

**Parametric memory** is knowledge encoded in trained model weights. The Discord documentation vector store is **external knowledge memory**: it supplies source passages at query time. **Conversational memory** is prior user, assistant, and tool messages. Independent LLM calls do not inherently share that history; the application must supply or restore it. These three forms have different update and trust properties.

A conceptual conditional-generation model is

\[
P_\theta(y_t\mid x_t,H_{<t},D_t,T_t),
\]

where \(y_t\) is the current answer, \(x_t\) the current request, \(H_{<t}\) prior conversation, \(D_t\) retrieved document evidence, and \(T_t\) current tool observations such as time. This is a conceptual dependency diagram, not a promise that every variable is always present. For a context-dependent documentation request, rewrite \(x'_t=R(x_t,H_{<t})\) into a standalone focused query, then compute \(q=E(x'_t)\) with the compatible retrieval embedding model. For example, “What variables does **that tutorial** need?” should become a query naming the previously identified tutorial, when the antecedent is reliable.

The model's context budget includes system instructions, tool schemas, selected history, retrieved passages, and output allowance. Dense attention's score computation is roughly \(O(n^2d)\) when sequence length is \(n\) and attention width is proportional to \(d\); total runtime and memory depend on architecture and implementation. Long history also competes with evidence for context even if attention is optimized.

### Proposed memory architecture

- Continue using `MessagesState` and preserve ordered `HumanMessage`, `AIMessage`, and `ToolMessage` history with matching tool-call/result IDs.
- Compile the graph with `InMemorySaver` for an initial multi-turn demonstration. Pass `configurable.thread_id` on each invocation: reuse one ID for related turns and use different IDs for independent conversations. The [LangGraph persistence guide](https://docs.langchain.com/oss/python/langgraph/persistence) documents this checkpointer and thread-scoped state pattern.
- Treat thread IDs as conversation selectors, **not authentication**. The application must associate a thread with the correct user and enforce access boundaries. A guessed or reused ID must not expose another user's messages.
- Keep checkpoint storage separate from the Discord documentation vector store. `InMemorySaver` loses state when the process exits. If restart persistence becomes required, evaluate a separate SQLite checkpointer and its additional package against the pinned LangGraph version. [LangGraph checkpointers guide](https://docs.langchain.com/oss/python/langgraph/checkpointers).
- Use full message history for short lab conversations while monitoring token use. Consider a bounded window, summarization, or semantic memory only after a measured context problem; preserve required source evidence and complete tool-call/result pairs when trimming.

### Contextual documentation search

Initially let the tool-calling LLM resolve conversational references before calling `search_discord_docs`. Search with a standalone query that names the topic or tutorial. Avoid embedding the entire conversation indiscriminately, since unrelated turns can dilute retrieval. If multiple tutorials fit “that tutorial,” ask which one the user means instead of guessing. Verify that any resolved topic is actually supported by the permitted corpus; conversation history identifies the referent but does not create source evidence.

### Proposed `get_time` contract

`get_time(timezone: str = "UTC")` obtains a fresh clock reading with `datetime.now(ZoneInfo(timezone))`, using an IANA timezone identifier. Return the canonical/requested timezone identifier, ISO date, local time, and an **offset-aware** ISO datetime. Define a stable structured or formatted tool result before coding. Handle `ZoneInfoNotFoundError` as an explicit invalid-zone or missing-data result; distinguish invalid input from absent timezone data where feasible. Use UTC when no timezone is supplied unless a user/application timezone is configured. Never hardcode offsets or derive “today” from the model's pretrained knowledge. [Python `datetime`](https://docs.python.org/3/library/datetime.html); [Python `zoneinfo`](https://docs.python.org/3/library/zoneinfo.html).

`ZoneInfo` uses system IANA data or the first-party `tzdata` package if installed; add `tzdata` for deployments without system data. Date and offset are properties of the requested zone **at the queried instant**, so test rollover near midnight and daylight-saving changes using controlled reference instants. Do not compare a real-clock test to a hardcoded date.

### Multi-turn assignment scenario

| Turn | Expected behavior |
| --- | --- |
| 1. “What are Linked Roles in Discord?” | Search the permitted documentation, answer from retrieved evidence if present, and checkpoint the conversation state. |
| 2. “Give me the `.env` variables needed for that tutorial, with a comment header containing today's date.” | Restore the same thread; resolve “that tutorial” to Linked Roles; search for **verified** variable names; call `get_time` in the chosen timezone; combine results into `.env`-style output with placeholders for secret values; record observable tool calls, arguments, results, and final answer. |

The documentation and time tools may run in either order or in parallel if the model/provider and graph support it. **Corpus check:** confirm that the assigned Activities/Tutorials files actually include the Linked Roles tutorial and its environment-variable instructions. If not, the agent should explain the evidence gap instead of inventing variables or pulling in unapproved sources. A new thread asked about “that tutorial” without a referent should request clarification.

### Failure cases and later acceptance checks

| Failure | Check or response |
| --- | --- |
| Missing/wrong thread ID | Verify same-thread continuity and new-thread isolation. |
| Cross-user leakage | Bind thread access to user identity in application code; test unauthorized access. |
| Ambiguous reference sent straight to vector search | Inspect rewritten query or require clarification. |
| Context exhaustion or broken tool-message pairs | Count context tokens and preserve complete call/result groups under any trimming policy. |
| Process restart loses in-memory state | Document demo scope; test SQLite or another durable saver if persistence is required. |
| Invalid timezone or absent zone data | Return an explicit error and include `tzdata` where needed. |
| Wrong date around local midnight | Test controlled UTC instants in zones on different calendar dates. |
| Invented environment names or exposed credentials | Match names to retrieved tutorial passages; use placeholders, never real secrets. |

**Acceptance checks for the eventual build:** same-thread follow-up resolves Linked Roles when supported; separate threads are isolated; a new ambiguous thread asks for clarification; both tools are observed on the combined request; time output includes an offset-aware ISO datetime and explicit invalid-zone behavior; controlled-instant tests cover date rollover; environment variable names are traceable to permitted source text; no real credentials appear; traces record tool arguments and observations. Verify dependency versions and the original quiz before treating this example as a required grading scenario.

**Pending decisions:** durable checkpoint backend, user timezone configuration, LLM provider/model, context limits, exact time-result schema, and installed dependency versions.

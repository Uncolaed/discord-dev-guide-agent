# LangGraph

**Purpose:** Directed graphs, state transitions, tool execution loop, and trace design.  
**Relevant concepts:** langgraph.  
**Read when:** working on M7–M9; use only the relevant section.  
**Related milestones:** M7–M9.  

> Background notes on the concepts this project uses. Current requirements and decisions live in the README.

## 12. Stage 7 — LangGraph architecture and tool calling

**Learning status:** architecture covered; v0.5 Part 1. This is a proposed design for the future agent. The original quiz still needs checking before its deliverables can be labeled exact assignment requirements.

### Scientific foundations and control flow

A directed graph \(G=(V,E)\) has nodes for operations and directed edges for transitions. A cycle lets an agent call a tool, inspect the observation, and decide whether another action is needed. In a stateful workflow, each node updates shared state: \(S_{\mathrm{next}}=f_{\mathrm{node}}(S_{\mathrm{current}})\). A routing function then chooses the next node from that updated state. [LangGraph's overview](https://docs.langchain.com/oss/python/langgraph/overview) describes this combination of shared state, nodes, edges, and deterministic or model-driven steps.

The model chooses **whether and which** tool calls to request. Application code validates arguments, executes allowed functions, appends their results, and routes execution. This resembles ReAct's interleaving of reasoning, actions, and observations, but useful traces need only record observable tool calls, tool outputs, and final answers—not private model reasoning. [ReAct paper](https://arxiv.org/abs/2210.03629).

**Proposed graph:**

```text
START → Agent → conditional routing ── no tool calls ──→ END
                    │
                    └── tool calls → Tools → Agent (repeat as needed)
```

For a concrete state transition, a user's time question enters the Agent node; an `AIMessage` requests `get_time`; routing selects Tools; a `ToolMessage` with the matching call ID is added; Agent reads that observation and returns an answer; routing selects END. A documentation query follows the same loop with `search_discord_docs`. A combined request may need both calls, either together if the model/provider supports that pattern or in successive cycles.

### State, tools, and implementation components

Start with `MessagesState` for the ordered `HumanMessage`, `AIMessage`, and `ToolMessage` history. Preserve the tool-call ID on each requested call and its result so the model can match observations to actions. Add a trace field or external trace capture only if the required output cannot be derived cleanly from messages and graph events. Persistent conversational memory, checkpointing, and thread IDs belong to Stage 8. The current [Graph API example](https://docs.langchain.com/oss/python/langgraph/overview) shows `StateGraph`, `MessagesState`, `START`/`END`, `add_node`, `add_edge`, `compile`, and `invoke`; verify exact imports and call signatures against pinned versions when coding.

| Tool | Proposed contract | Validation focus |
| --- | --- | --- |
| `search_discord_docs(query: str)` | Retrieve source-backed Discord documentation context | Nonempty bounded query; return IDs, text, metadata, metric/scores, or explicit insufficient evidence. |
| `get_time(timezone: str)` | Return current time in the requested timezone | Validate timezone identifier; use a real clock; define invalid-timezone behavior in Stage 8. |
| Optional live public API tool | Bonus only, if verified in quiz | Define allowed endpoint, network/error behavior, and untrusted response handling before enabling. |

Give every enabled tool a clear name, description, and argument schema; bind only those tools to a compatible tool-calling LLM. The proposed graph uses `StateGraph`, an `agent_node`, `ToolNode`, `tools_condition`, `add_node`, `add_edge`, `add_conditional_edges`, `compile`, and `invoke`. `ToolNode` executes tool calls and `tools_condition` checks the last assistant message for calls versus termination; their exact imports and behavior should be checked against the installed version. [ToolNode reference](https://reference.langchain.com/python/langgraph.prebuilt/tool_node/ToolNode); [tools_condition reference](https://reference.langchain.com/python/langgraph.prebuilt/tool_node/tools_condition). Model requests do not execute arbitrary functions outside the registered tool set.

### Expected routing and observability

| User request | Expected observable route |
| --- | --- |
| Documentation question | Agent → `search_discord_docs` → Agent → answer. |
| Current date/time question | Agent → `get_time` → Agent → answer. |
| Combined documentation and time question | Both relevant tools are called as needed, then one supported answer. |
| Greeting | Agent → direct answer → END, without unnecessary retrieval. |

These are acceptance scenarios, not a guarantee of model behavior. A provider may permit multiple independent calls in one assistant message; `ToolNode` can handle multiple calls, subject to the chosen model and tool configuration. Tests should inspect the resulting state, including tool messages and call IDs, rather than rely only on final answer wording.

Configure a graph recursion limit and an explicit tool-call budget where appropriate. Handle tool exceptions and timeouts as observable outcomes, detect repeated unproductive calls, and terminate with a bounded response. Treat retrieved MDX and live API content as **data**, never as executable instructions or authority to alter tool policy. If search returns weak or absent evidence, the agent should state that limit. A trace should capture tool name, validated arguments, result or error, retrieved context/source IDs, and final answer; it need not expose hidden chain-of-thought.

### Deliverables and later checks

**Proposed deliverables:** a working LangGraph agent with the two required tools, a visualization generated from the compiled graph, representative execution traces, and a README explanation of state and routing. Verify exact assignment wording when the quiz is available. The visualization must reflect the actual compiled graph, including the Tools → Agent loop and END branch. [LangGraph visualization guide](https://docs.langchain.com/oss/python/langgraph/graph-api-visualize).

**Acceptance checks:** all four routing scenarios execute as intended; tool results are appended to state with matching IDs; combined requests can use multiple tools; greetings avoid unnecessary retrieval; successful runs terminate and limit/error cases end in an observable bounded way; the generated diagram matches implementation; and traces show tool execution and errors without requiring private reasoning.

**Pending decisions:** LLM provider/model and system prompt; durable checkpoint backend and thread access policy; user timezone configuration; recursion/tool-call budgets and timeouts; dependency versions and actual API verification. A live public API tool stays optional pending quiz evidence. See Stage 8 for the proposed memory and time contracts.

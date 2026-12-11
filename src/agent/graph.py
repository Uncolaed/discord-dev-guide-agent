"""LangGraph agent wiring the two tools to a chat model (M8).

Topology:

    START -> agent -> (tools -> agent)* -> END

The model decides when to call a tool. `tools_condition` routes on the presence
of tool calls; the recursion limit bounds tool loops, and ToolNode turns tool
exceptions into messages the model can see instead of crashing the run.
"""

from __future__ import annotations

from typing import Any

from langchain_core.messages import AIMessage, SystemMessage
from langchain_core.tools import tool
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from . import tools as tool_impl

SYSTEM_PROMPT = """You are a documentation assistant for Discord Activities and the official Discord developer tutorials.

Rules:
- For any question about how Discord features work, call search_discord_docs first. Answer only from what it returns.
- Cite the source path and heading for every factual claim, e.g. `developers/activities/networking.mdx > Using External Resources`.
- search_discord_docs returns a cosine distance where lower is better; distances above ~0.6 usually mean weak evidence.
- If the results do not contain the answer, say so plainly and name what is missing. Never fill the gap from memory.
- For the current date or time, call get_time. Never guess it.
- get_discord_status reports live platform status from discordstatus.com. Use it only when asked whether Discord itself is down or degraded; it never answers a question about how the API works.
- Reuse recent conversation context to interpret follow-ups, e.g. "that tutorial" refers to the previous answer's tutorial.
- Call search_discord_docs at most once per user question. Write one specific query. Only search a second time if the first returned nothing relevant; if the results are related but incomplete, answer from them and name the gap.
- Never print a real token or secret; use placeholders such as <your client secret>.
"""


@tool
def search_discord_docs(query: str, k: int = tool_impl.DEFAULT_K) -> dict:
    """Search the Discord Activities guides and developer tutorials.

    Args:
        query: What to look for. Be specific; include the feature name.
        k: How many passages to return (1-25).
    """
    return tool_impl.search_discord_docs(query, k)


@tool
def get_time(timezone: str = "UTC") -> dict:
    """Current date and time for an IANA timezone, e.g. 'Europe/Berlin'."""
    return tool_impl.get_time(timezone)


@tool
def get_discord_status() -> dict:
    """Live Discord platform status (discordstatus.com), not documentation."""
    return tool_impl.get_discord_status()


TOOLS = [search_discord_docs, get_time, get_discord_status]


def build_agent(model: Any, checkpointer: Any | None = None):
    """Compile the graph. `model` is any chat model that supports tool calling."""
    bound = model.bind_tools(TOOLS)

    def call_model(state: MessagesState) -> dict:
        response: AIMessage = bound.invoke([SystemMessage(SYSTEM_PROMPT), *state["messages"]])
        return {"messages": [response]}

    graph = StateGraph(MessagesState)
    graph.add_node("agent", call_model)
    graph.add_node("tools", ToolNode(TOOLS, handle_tool_errors=True))
    graph.add_edge(START, "agent")
    graph.add_conditional_edges("agent", tools_condition, {"tools": "tools", END: END})
    graph.add_edge("tools", "agent")
    return graph.compile(checkpointer=checkpointer or InMemorySaver())


# Roughly two graph steps per tool round trip; keeps a runaway loop bounded.
RECURSION_LIMIT = 12

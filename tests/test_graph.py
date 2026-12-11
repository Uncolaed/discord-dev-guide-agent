from collections.abc import Sequence
from typing import Any

import pytest
from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langgraph.errors import GraphRecursionError

from agent.graph import RECURSION_LIMIT, build_agent


class ScriptedModel(BaseChatModel):
    """Plays back a fixed list of AIMessages; ignores the prompt."""

    responses: list[AIMessage]
    calls: int = 0

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools: Sequence[Any], **kwargs: Any) -> "ScriptedModel":
        return self

    def _generate(
        self,
        messages: list[Any],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        message = self.responses[min(self.calls, len(self.responses) - 1)].model_copy(deep=True)
        # Real models mint new ids; reusing them makes LangGraph deduplicate the
        # state update and quietly end the run.
        message.id = f"msg-{self.calls}"
        if message.tool_calls:
            message.tool_calls = [
                {**tool_call, "id": f"{tool_call['id']}-{self.calls}"} for tool_call in message.tool_calls
            ]
        self.calls += 1
        return ChatResult(generations=[ChatGeneration(message=message)])


def call(name: str, args: dict, call_id: str) -> AIMessage:
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": call_id}])


def ask(agent, text: str, thread: str = "t1") -> list[Any]:
    return agent.invoke(
        {"messages": [HumanMessage(text)]},
        config={"configurable": {"thread_id": thread}, "recursion_limit": RECURSION_LIMIT},
    )["messages"]


def test_greeting_needs_no_tool():
    agent = build_agent(ScriptedModel(responses=[AIMessage("I can answer questions about Discord Activities.")]))
    messages = ask(agent, "Hi, what can you help me with?")
    assert not [m for m in messages if isinstance(m, ToolMessage)]
    assert messages[-1].content.startswith("I can answer")


def test_docs_question_routes_through_the_tool_and_keeps_the_pair():
    agent = build_agent(
        ScriptedModel(
            responses=[
                call("search_discord_docs", {"query": "Invalid Shard gateway close code", "k": 3}, "c1"),
                AIMessage("Code 4011 means Invalid Shard. You may reconnect."),
            ]
        )
    )
    messages = ask(agent, "What's the close code for Invalid Shard?")
    tool_messages = [m for m in messages if isinstance(m, ToolMessage)]
    assert len(tool_messages) == 1
    assert tool_messages[0].tool_call_id.startswith("c1")
    assert "4011" in str(tool_messages[0].content)
    assert messages[-1].content.startswith("Code 4011")


def test_time_question_uses_the_time_tool():
    agent = build_agent(
        ScriptedModel(
            responses=[call("get_time", {"timezone": "Asia/Tokyo"}, "t1"), AIMessage("It is 2026-12-11 there.")]
        )
    )
    messages = ask(agent, "What's today's date in Tokyo?")
    tool_message = next(m for m in messages if isinstance(m, ToolMessage))
    assert '"timezone": "Asia/Tokyo"' in str(tool_message.content)


def test_tool_errors_are_returned_to_the_model_not_raised():
    agent = build_agent(
        ScriptedModel(
            responses=[
                call("get_time", {"timezone": "Mars/Olympus_Mons"}, "bad"),
                AIMessage("That timezone is not valid."),
            ]
        )
    )
    messages = ask(agent, "What time is it on Mars?")
    tool_message = next(m for m in messages if isinstance(m, ToolMessage))
    assert "error" in str(tool_message.content)
    assert messages[-1].content.startswith("That timezone")


def test_threads_are_isolated():
    agent = build_agent(ScriptedModel(responses=[AIMessage("ok")]))
    ask(agent, "first thread", thread="a")
    ask(agent, "second thread", thread="b")
    state_a = agent.get_state({"configurable": {"thread_id": "a"}})
    state_b = agent.get_state({"configurable": {"thread_id": "b"}})
    assert [m.content for m in state_a.values["messages"]] == ["first thread", "ok"]
    assert [m.content for m in state_b.values["messages"]] == ["second thread", "ok"]


def test_same_thread_accumulates_history():
    agent = build_agent(ScriptedModel(responses=[AIMessage("ok")]))
    ask(agent, "first", thread="x")
    ask(agent, "second", thread="x")
    state = agent.get_state({"configurable": {"thread_id": "x"}})
    assert [m.content for m in state.values["messages"] if isinstance(m, HumanMessage)] == ["first", "second"]


def test_a_runaway_tool_loop_is_bounded():
    loop = ScriptedModel(responses=[call("get_time", {"timezone": "UTC"}, "again")])
    agent = build_agent(loop)
    with pytest.raises(GraphRecursionError):
        ask(agent, "loop forever")
    assert loop.calls < RECURSION_LIMIT

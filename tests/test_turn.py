from langchain_core.messages import AIMessage
from test_graph import ScriptedModel, call

from agent.turn import ToolCall, stream_turn, text_of


def test_streamed_fragments_keep_the_space_between_them():
    blocks = [{"type": "text", "text": "Linked"}, {"type": "text", "text": " roles are"}]
    assert text_of(blocks, strip=False) == "Linked roles are"
    assert text_of(blocks) == "Linked roles are"
    assert text_of([{"type": "text", "text": "  padded  "}]) == "padded"


def test_events_arrive_in_order_and_the_trace_is_last():
    agent_model = ScriptedModel(
        responses=[
            call("get_time", {"timezone": "UTC"}, "c1"),
            AIMessage("It is noon."),
        ]
    )
    from agent.graph import build_agent

    events = list(stream_turn(build_agent(agent_model), "what time is it?", "t1"))

    kinds = [type(event).__name__ for event in events]
    assert kinds[0] == "ToolCall"
    assert "ToolResult" in kinds
    assert kinds[-1] == "Done"
    assert isinstance(events[0], ToolCall) and events[0].name == "get_time"

    trace = events[-1].trace
    assert trace["question"] == "what time is it?"
    assert trace["answer"] == "It is noon."
    assert trace["tool_calls"][0]["name"] == "get_time"
    assert trace["latency_s"] >= 0


def test_the_engine_prints_nothing(capsys):
    """Rendering is the front-end's job; the engine must stay silent."""
    from agent.graph import build_agent

    list(stream_turn(build_agent(ScriptedModel(responses=[AIMessage("quiet")])), "hi", "t2"))
    assert capsys.readouterr().out == ""

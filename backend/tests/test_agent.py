from app.agent.runner import MAX_STEPS, run_agent
from app.agent.tools import Tool, build_tools
from app.errors import NotFoundError
from app.llm.anthropic_provider import AnthropicProvider
from app.llm.base import LLMResponse, Message, ToolCall, ToolSpec
from app.ontology import load_ontology

ONTO = load_ontology()


class ScriptedProvider:
    """Plays back prepared model responses and records what it was sent."""

    name = "scripted"

    def __init__(self, responses):
        self.responses = list(responses)
        self.seen: list[list[Message]] = []

    async def complete(self, messages, *, system="", tools=None, max_tokens=2048):
        self.seen.append(list(messages))
        return self.responses.pop(0)


def _call(name, **args):
    return LLMResponse(text="", tool_calls=[ToolCall(f"c-{name}", name, args)], stop_reason="")


def _fake_tools():
    async def lookup(key):
        if key == "missing":
            raise NotFoundError("no such thing")
        return {"key": key, "status": "available"}

    async def propose_action(action_type, parameters):
        return {"action_id": 7, "status": "proposed"}

    spec = ToolSpec("lookup", "", {"type": "object"})
    return {
        "lookup": Tool(spec, lookup),
        "propose_action": Tool(ToolSpec("propose_action", "", {}), propose_action),
    }


async def test_loop_runs_tools_and_feeds_results_back():
    provider = ScriptedProvider(
        [
            _call("lookup", key="L1"),
            _call("propose_action", action_type="QuarantineLot", parameters={"lot_id": "L1"}),
            LLMResponse(text="격리를 제안했어요.", tool_calls=[], stop_reason="end_turn"),
        ]
    )
    result = await run_agent(provider, ONTO, "L1 어때?", tools=_fake_tools())
    assert result.answer == "격리를 제안했어요."
    assert [t["tool"] for t in result.trace] == ["lookup", "propose_action"]
    assert result.proposed_actions == [7]
    tool_msg = provider.seen[1][-1]
    assert tool_msg.role == "tool" and '"available"' in tool_msg.content


async def test_tool_errors_go_back_to_the_model_instead_of_crashing():
    provider = ScriptedProvider(
        [
            _call("lookup", key="missing"),
            _call("lookup", wrong_arg=1),
            _call("no_such_tool"),
            LLMResponse(text="찾을 수 없어요.", tool_calls=[], stop_reason="end_turn"),
        ]
    )
    result = await run_agent(provider, ONTO, "?", tools=_fake_tools())
    assert [t["ok"] for t in result.trace] == [False, False, False]
    assert "no such thing" in provider.seen[1][-1].content
    assert result.answer == "찾을 수 없어요."


async def test_step_limit_stops_runaway_loops():
    provider = ScriptedProvider([_call("lookup", key="x")] * MAX_STEPS)
    result = await run_agent(provider, ONTO, "?", tools=_fake_tools())
    assert result.steps == MAX_STEPS and "단계 제한" in result.answer


def test_toolbox_matches_ontology():
    tools = build_tools(ONTO)
    assert {"defect_root_cause", "search_documents", "propose_action"} <= set(tools)
    enum = tools["propose_action"].spec.input_schema["properties"]["action_type"]["enum"]
    assert set(enum) == {a.name for a in ONTO.action_types}


def test_anthropic_groups_parallel_tool_results_in_one_message():
    calls = [ToolCall("a", "x", {}), ToolCall("b", "y", {})]
    wire = AnthropicProvider._to_wire(
        [
            Message(role="user", content="q"),
            Message(role="assistant", tool_calls=calls),
            Message(role="tool", content="1", tool_call_id="a"),
            Message(role="tool", content="2", tool_call_id="b"),
        ]
    )
    assert len(wire) == 3
    assert [b["tool_use_id"] for b in wire[2]["content"]] == ["a", "b"]

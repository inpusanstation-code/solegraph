import httpx
import pytest

from app.config import Settings
from app.errors import UpstreamUnavailableError
from app.llm import Message, ToolCall, get_provider
from app.llm.anthropic_provider import AnthropicProvider
from app.llm.ollama_provider import OllamaProvider


def test_factory_selects_provider():
    assert isinstance(get_provider(Settings(llm_provider="anthropic")), AnthropicProvider)
    assert isinstance(get_provider(Settings(llm_provider="ollama")), OllamaProvider)


def test_anthropic_wire_format_for_tool_round_trip():
    msgs = [
        Message(role="user", content="EVA 납기 지연 영향은?"),
        Message(
            role="assistant",
            tool_calls=[ToolCall(id="t1", name="graph_query", arguments={"supplier": "A"})],
        ),
        Message(role="tool", content="[...]", tool_call_id="t1"),
    ]
    wire = AnthropicProvider._to_wire(msgs)
    assert wire[1]["content"][0]["type"] == "tool_use"
    assert wire[2] == {
        "role": "user",
        "content": [{"type": "tool_result", "tool_use_id": "t1", "content": "[...]"}],
    }


async def test_ollama_parses_tool_calls(monkeypatch):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "message": {
                    "content": "",
                    "tool_calls": [{"function": {"name": "graph_query", "arguments": {"x": 1}}}],
                }
            },
        )

    real = httpx.AsyncClient
    monkeypatch.setattr(
        httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler), **kw)
    )
    resp = await OllamaProvider("http://ollama", "m").complete([Message(role="user", content="hi")])
    assert resp.tool_calls[0].name == "graph_query"
    assert resp.stop_reason == "tool_use"


async def test_ollama_unreachable_maps_to_upstream_error(monkeypatch):
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    real = httpx.AsyncClient
    monkeypatch.setattr(
        httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler), **kw)
    )
    with pytest.raises(UpstreamUnavailableError):
        await OllamaProvider("http://ollama", "m").complete([Message(role="user", content="hi")])

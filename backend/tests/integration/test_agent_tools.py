"""The agent's real tools against real databases, driven by a scripted model.

This checks the plumbing (tools -> API features -> DB) without needing an LLM key.
"""

import httpx
import pytest

from app.agent.runner import run_agent
from app.db import graph, postgres
from app.llm.base import LLMResponse, ToolCall
from app.main import app
from app.ontology import load_ontology
from app.rag.store import ingest


class Scripted:
    name = "scripted"

    def __init__(self, responses):
        self.responses = list(responses)

    async def complete(self, messages, *, system="", tools=None, max_tokens=2048):
        return self.responses.pop(0)


def _call(i, name, **args):
    return LLMResponse(text="", tool_calls=[ToolCall(f"c{i}", name, args)], stop_reason="")


@pytest.fixture
async def onto(seeded_graph):
    await ingest()
    yield load_ontology()
    await graph.close()
    await postgres.close()


async def test_root_cause_investigation_ends_in_a_proposal(onto):
    provider = Scripted(
        [
            _call(
                1,
                "defect_root_cause",
                defect_type="bond_gap",
                since="2026-11-01",
                until="2026-12-01",
            ),
            _call(2, "search_documents", query="접착 들뜸 급증 시 조치"),
            _call(
                3,
                "propose_action",
                action_type="HoldProductionOrder",
                parameters={"prod_order_id": "PRD-0244", "reason": "agent test"},
            ),
            LLMResponse(text="done", tool_calls=[], stop_reason="end_turn"),
        ]
    )
    result = await run_agent(provider, onto, "11월 접착 불량 원인은?")
    assert all(t["ok"] for t in result.trace), result.trace
    assert "LOT-ADH-02-1110" in result.trace[0]["result_preview"]
    assert "SOP-ADH-02" in result.trace[1]["result_preview"]
    [action_id] = result.proposed_actions

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        action = (await c.get(f"/actions/{action_id}")).json()
        await c.post(f"/actions/{action_id}/reject", json={"decided_by": "test"})
    assert action["status"] == "proposed" and action["proposed_by"] == "agent"

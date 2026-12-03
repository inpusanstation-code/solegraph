"""The agent's toolbox: each tool is a thin wrapper around an existing API feature.

The agent never touches the databases directly. It can only do what an operator
could do through the API, and the only tool that changes anything just *proposes*
an action, which a person must approve.
"""

import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import date
from typing import Any

from app.actions import service as actions
from app.functions import analytics
from app.llm.base import ToolSpec
from app.ontology import Ontology
from app.ontology import service as objects
from app.rag import store

MAX_RESULT_CHARS = 6000


@dataclass
class Tool:
    spec: ToolSpec
    run: Callable[..., Awaitable[Any]]


def _obj(props: dict, required: list[str]) -> dict:
    return {"type": "object", "properties": props, "required": required}


def build_tools(onto: Ontology) -> dict[str, Tool]:
    type_names = [o.name for o in onto.object_types]
    action_names = [a.name for a in onto.action_types]
    defect_types = onto.object_type("Defect").properties["defect_type"].enum or []

    async def describe_ontology() -> dict:
        return {
            "object_types": {
                o.name: {"key": o.primary_key, "properties": list(o.properties)}
                for o in onto.object_types
            },
            "links": [f"({lk.from_})-[{lk.name}]->({lk.to})" for lk in onto.link_types],
            "actions": {
                a.name: {
                    "target": a.target,
                    "parameters": list(a.parameters),
                    "description": a.description,
                }
                for a in onto.action_types
            },
        }

    async def find_objects(object_type: str, filters: dict | None = None, limit: int = 20):
        filters = {k: str(v) for k, v in (filters or {}).items()}
        return await objects.list_objects(onto, object_type, filters, min(limit, 50), 0)

    async def get_object(object_type: str, key: str):
        return await objects.get_object(onto, object_type, key)

    async def get_neighbors(object_type: str, key: str, link: str | None = None, depth: int = 1):
        return await objects.neighbors(onto, object_type, key, link, depth, 60)

    async def supplier_delay_impact(supplier_id: str, delay_days: int):
        return await analytics.supplier_delay_impact(supplier_id, delay_days)

    async def defect_root_cause(defect_type: str, since: str, until: str):
        return await analytics.defect_root_cause(
            defect_type, date.fromisoformat(since), date.fromisoformat(until)
        )

    async def search_documents(query: str):
        return await store.search(query, 3)

    async def propose_action(action_type: str, parameters: dict):
        result = await actions.propose(onto, action_type, parameters, "agent", "proposed by AI")
        return {
            "action_id": result["action_id"],
            "status": result["status"],
            "changes": result["changes"],
            "note": "Proposal only. A person must approve it in the action inbox.",
        }

    specs = [
        (
            describe_ontology,
            "describe_ontology",
            (
                "List object types, their properties, links and available actions. Call this "
                "first if you are unsure what exists."
            ),
            _obj({}, []),
        ),
        (
            find_objects,
            "find_objects",
            "List objects of one type, optionally filtered by exact property values.",
            _obj(
                {
                    "object_type": {"type": "string", "enum": type_names},
                    "filters": {"type": "object", "description": "property -> value"},
                    "limit": {"type": "integer", "default": 20},
                },
                ["object_type"],
            ),
        ),
        (
            get_object,
            "get_object",
            "Get one object's properties and how many links of each type it has.",
            _obj(
                {"object_type": {"type": "string", "enum": type_names}, "key": {"type": "string"}},
                ["object_type", "key"],
            ),
        ),
        (
            get_neighbors,
            "get_neighbors",
            "Get the objects connected to one object (depth 1-3), optionally via one link type.",
            _obj(
                {
                    "object_type": {"type": "string", "enum": type_names},
                    "key": {"type": "string"},
                    "link": {"type": "string"},
                    "depth": {"type": "integer", "default": 1},
                },
                ["object_type", "key"],
            ),
        ),
        (
            supplier_delay_impact,
            "supplier_delay_impact",
            (
                "If a supplier's open deliveries arrive N days late, which production orders and "
                "customer orders slip, and how much slack is left before the due date?"
            ),
            _obj(
                {
                    "supplier_id": {"type": "string"},
                    "delay_days": {"type": "integer", "minimum": 1, "maximum": 90},
                },
                ["supplier_id", "delay_days"],
            ),
        ),
        (
            defect_root_cause,
            "defect_root_cause",
            (
                "Rank material lots, suppliers (by lift = defect rate with / without) and machines "
                "(by share) for one defect type in a date range. Results are suspects, not proof."
            ),
            _obj(
                {
                    "defect_type": {"type": "string", "enum": defect_types},
                    "since": {"type": "string", "format": "date"},
                    "until": {"type": "string", "format": "date"},
                },
                ["defect_type", "since", "until"],
            ),
        ),
        (
            search_documents,
            "search_documents",
            "Search the quality manuals and SOPs (procedures, criteria, who approves what).",
            _obj({"query": {"type": "string"}}, ["query"]),
        ),
        (
            propose_action,
            "propose_action",
            (
                "Propose a change (e.g. quarantine a lot). It is NOT applied until a person "
                "approves it. Only propose when the evidence supports it."
            ),
            _obj(
                {
                    "action_type": {"type": "string", "enum": action_names},
                    "parameters": {"type": "object"},
                },
                ["action_type", "parameters"],
            ),
        ),
    ]
    return {name: Tool(ToolSpec(name, desc, schema), fn) for fn, name, desc, schema in specs}


def to_text(result: Any) -> str:
    """Tool results go back to the model as compact JSON, truncated if huge."""
    out = json.dumps(result, ensure_ascii=False, default=str)
    if len(out) > MAX_RESULT_CHARS:
        out = out[:MAX_RESULT_CHARS] + ' ... (truncated, narrow the query)"'
    return out

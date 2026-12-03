"""End-to-end checks through the HTTP API: the planted scenarios must be found."""

import httpx
import pytest

from app.db import graph, postgres
from app.main import app


@pytest.fixture
async def client(seeded_graph):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
    # each test runs in its own event loop, so drop connections bound to this one
    await graph.close()
    await postgres.close()


async def test_ontology_summary(client):
    body = (await client.get("/ontology")).json()
    assert len(body["object_types"]) == 12
    assert {a["name"] for a in body["action_types"]} >= {"QuarantineLot"}


async def test_list_filter_and_detail(client):
    r = await client.get("/objects/MaterialLot", params={"status": "available", "limit": 5})
    body = r.json()
    assert r.status_code == 200 and len(body["items"]) == 5
    assert all(i["status"] == "available" for i in body["items"])
    detail = (await client.get("/objects/MaterialLot/LOT-ADH-02-1110")).json()
    assert {"link": "CONSUMED", "direction": "in", "count": 19} in detail["links"]


async def test_errors_are_clear(client):
    assert (await client.get("/objects/Spaceship")).status_code == 404
    assert (await client.get("/objects/MaterialLot/NOPE")).status_code == 404
    assert (await client.get("/objects/MaterialLot", params={"color": "red"})).status_code == 400


async def test_neighbors_returns_graph(client):
    body = (await client.get("/objects/MaterialLot/LOT-ADH-02-1110/neighbors")).json()
    ids = {n["id"] for n in body["nodes"]}
    assert "MaterialLot:LOT-ADH-02-1110" in ids
    assert any(e["type"] == "CONSUMED" for e in body["edges"])


async def test_sc1_supplier_delay_finds_late_rush_order(client):
    r = await client.get(
        "/functions/supplier-delay-impact", params={"supplier_id": "SUP-EVA-1", "delay_days": 5}
    )
    body = r.json()
    assert body["summary"]["late"] >= 1
    assert body["impacts"][0]["customer_order"] == "CO-0151"


async def test_sc2_root_cause_finds_bad_lot_and_machine(client):
    lots = (
        await client.get("/functions/defect-root-cause", params={"defect_type": "bond_gap"})
    ).json()
    assert lots["suspect_lots"][0]["lot_id"] == "LOT-ADH-02-1110"
    machines = (
        await client.get(
            "/functions/defect-root-cause",
            params={"defect_type": "stitching", "since": "2026-10-15", "until": "2026-11-05"},
        )
    ).json()
    assert machines["suspect_machines"][0]["machine_id"] == "M-STI1-03"

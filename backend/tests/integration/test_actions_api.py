"""Action lifecycle against real databases: propose -> approve/reject, with writeback."""

import httpx
import pytest

from app.db import graph, postgres
from app.main import app

LOT = "LOT-ADH-02-1110"


@pytest.fixture
async def client(seeded_graph):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
    await graph.close()
    await postgres.close()


async def _lot_status(client):
    return (await client.get(f"/objects/MaterialLot/{LOT}")).json()["properties"]["status"]


async def test_quarantine_lifecycle_writes_back(client):
    r = await client.post(
        "/actions/QuarantineLot",
        json={"parameters": {"lot_id": LOT, "reason": "bond_gap spike"}, "proposed_by": "qa"},
    )
    assert r.status_code == 201, r.text
    proposal = r.json()
    assert proposal["status"] == "proposed"
    assert proposal["changes"] == {"status": "quarantined"}
    assert await _lot_status(client) == "available"  # nothing changes before approval

    inbox = (await client.get("/actions", params={"status": "proposed"})).json()
    assert proposal["action_id"] in [a["action_id"] for a in inbox]

    r = await client.post(
        f"/actions/{proposal['action_id']}/approve", json={"decided_by": "manager"}
    )
    assert r.json()["status"] == "applied"
    assert await _lot_status(client) == "quarantined"  # graph updated

    # deciding twice is refused; quarantining again violates the precondition
    again = await client.post(
        f"/actions/{proposal['action_id']}/approve", json={"decided_by": "manager"}
    )
    assert again.status_code == 409
    dup = await client.post(
        "/actions/QuarantineLot",
        json={"parameters": {"lot_id": LOT, "reason": "again"}, "proposed_by": "qa"},
    )
    assert dup.status_code == 409

    # put it back so other tests see the seeded state
    release = (
        await client.post(
            "/actions/ReleaseLot",
            json={"parameters": {"lot_id": LOT, "reason": "test cleanup"}, "proposed_by": "qa"},
        )
    ).json()
    await client.post(f"/actions/{release['action_id']}/approve", json={"decided_by": "manager"})
    assert await _lot_status(client) == "available"


async def test_reject_changes_nothing(client):
    proposal = (
        await client.post(
            "/actions/HoldProductionOrder",
            json={
                "parameters": {"prod_order_id": "PRD-0244", "reason": "EVA late"},
                "proposed_by": "agent",
            },
        )
    ).json()
    r = await client.post(
        f"/actions/{proposal['action_id']}/reject",
        json={"decided_by": "manager", "note": "reschedule instead"},
    )
    assert r.json()["status"] == "rejected"
    detail = (await client.get("/objects/ProductionOrder/PRD-0244")).json()
    assert detail["properties"]["status"] == "planned"


async def test_stale_proposal_fails_on_approval(client):
    """Two proposals for the same lot: the second one is approved after the first
    already changed the status, so its precondition no longer holds."""
    body = {"parameters": {"lot_id": "LOT-ADH-01-1031", "reason": "x"}, "proposed_by": "qa"}
    first = (await client.post("/actions/QuarantineLot", json=body)).json()
    second = (await client.post("/actions/QuarantineLot", json=body)).json()
    await client.post(f"/actions/{first['action_id']}/approve", json={"decided_by": "m"})
    r = (
        await client.post(f"/actions/{second['action_id']}/approve", json={"decided_by": "m"})
    ).json()
    assert r["status"] == "failed" and "quarantined" in r["note"]


async def test_cannot_approve_own_proposal(client):
    body = {"parameters": {"lot_id": "LOT-ADH-01-1114", "reason": "x"}, "proposed_by": "kim"}
    proposal = (await client.post("/actions/QuarantineLot", json=body)).json()
    r = await client.post(f"/actions/{proposal['action_id']}/approve", json={"decided_by": "kim"})
    assert r.status_code == 409
    await client.post(f"/actions/{proposal['action_id']}/reject", json={"decided_by": "kim"})


async def test_unknown_action_and_object(client):
    assert (
        await client.post("/actions/Explode", json={"parameters": {}, "proposed_by": "x"})
    ).status_code == 404
    r = await client.post(
        "/actions/QuarantineLot",
        json={"parameters": {"lot_id": "NOPE", "reason": "x"}, "proposed_by": "qa"},
    )
    assert r.status_code == 404

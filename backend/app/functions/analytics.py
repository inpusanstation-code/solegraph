"""Ontology Functions: read-only calculations on top of the graph.

Each function runs one or two Cypher queries to collect the facts, then does the
arithmetic in plain Python (`compute_*`). Keeping the arithmetic separate means it
can be unit-tested without a database, and the reasoning is easy to read.
"""

from collections import defaultdict
from datetime import date, timedelta

from app.db import graph
from app.errors import BadRequestError, NotFoundError
from app.ontology.service import to_json

TIGHT_SLACK_DAYS = 3
MIN_SUPPORT = 3  # a lot must appear in at least this many orders to be ranked


def _d(value) -> date:
    return value.to_native() if hasattr(value, "to_native") else value


# --- SC-1: supplier delay impact ----------------------------------------------

DELAY_QUERY = """
MATCH (s:Supplier {supplier_id: $supplier_id})
OPTIONAL MATCH (s)<-[:ORDERED_FROM]-(po:PurchaseOrder {status: 'open'})-[:ORDERS]->(m:Material)
OPTIONAL MATCH (m)<-[:USES]-(sm:ShoeModel)<-[:FOR_MODEL]-(co:CustomerOrder)<-[:PLACED]-(b:Brand),
               (co)<-[:FULFILLS]-(pr:ProductionOrder)
WHERE co.status IN ['open', 'in_production'] AND pr.status IN ['planned', 'on_hold']
RETURN s.name AS supplier, po.po_id AS po_id, po.promised_date AS promised,
       m.material_id AS material_id, m.name AS material,
       b.name AS brand, co.order_id AS order_id, co.due_date AS due, sm.name AS model,
       pr.prod_order_id AS prod_order_id, pr.planned_start AS start, pr.planned_end AS end
"""


def compute_delay_impact(rows: list[dict], delay_days: int) -> list[dict]:
    """A production order is hit when it was planned to start after the original
    delivery date but before the delayed one: it was counting on that delivery.
    Its start slips to the new arrival date and its end moves by the same amount."""
    impacts: dict[str, dict] = {}
    for r in rows:
        if r["po_id"] is None or r["prod_order_id"] is None:
            continue
        promised, start = _d(r["promised"]), _d(r["start"])
        arrival = promised + timedelta(days=delay_days)
        if not promised <= start < arrival:
            continue
        slip = (arrival - start).days
        new_end = _d(r["end"]) + timedelta(days=slip)
        slack = (_d(r["due"]) - new_end).days
        current = impacts.get(r["prod_order_id"])
        if current and current["slip_days"] >= slip:
            continue  # keep the worst delivery for each production order
        impacts[r["prod_order_id"]] = {
            "brand": r["brand"],
            "customer_order": r["order_id"],
            "model": r["model"],
            "production_order": r["prod_order_id"],
            "material": r["material"],
            "purchase_order": r["po_id"],
            "planned_start": start.isoformat(),
            "new_start": arrival.isoformat(),
            "slip_days": slip,
            "due_date": _d(r["due"]).isoformat(),
            "slack_days": slack,
            "risk": "late" if slack < 0 else "tight" if slack <= TIGHT_SLACK_DAYS else "ok",
            "path": f"Supplier -> {r['po_id']} -> {r['material_id']} -> {r['model']} "
            f"-> {r['order_id']} ({r['brand']})",
        }
    return sorted(impacts.values(), key=lambda x: x["slack_days"])


async def supplier_delay_impact(supplier_id: str, delay_days: int) -> dict:
    if not 1 <= delay_days <= 90:
        raise BadRequestError("delay_days must be between 1 and 90")
    async with graph.get_driver().session() as s:
        rows = [dict(r) async for r in await s.run(DELAY_QUERY, supplier_id=supplier_id)]
    if not rows:
        raise NotFoundError(f"Supplier '{supplier_id}' not found")
    impacts = compute_delay_impact(rows, delay_days)
    open_pos = sorted({(r["po_id"], to_json(r["promised"])) for r in rows if r["po_id"]})
    return {
        "supplier_id": supplier_id,
        "supplier": rows[0]["supplier"],
        "delay_days": delay_days,
        "open_purchase_orders": [{"po_id": p, "promised_date": d} for p, d in open_pos],
        "summary": {
            "affected_production_orders": len(impacts),
            "late": sum(i["risk"] == "late" for i in impacts),
            "tight": sum(i["risk"] == "tight" for i in impacts),
            "brands": sorted({i["brand"] for i in impacts}),
        },
        "impacts": impacts,
    }


# --- SC-2: defect root cause ------------------------------------------------------

ORDERS_QUERY = """
MATCH (pr:ProductionOrder)<-[:INSPECTS]-(i:Inspection)
WHERE i.inspected_at >= $since AND i.inspected_at <= $until
OPTIONAL MATCH (i)<-[:FOUND_IN]-(d:Defect {defect_type: $defect_type})
RETURN pr.prod_order_id AS prod_order_id, count(d) AS defects
"""

LOTS_QUERY = """
MATCH (pr:ProductionOrder)-[:CONSUMED]->(l:MaterialLot)-[:OF_MATERIAL]->(m:Material),
      (s:Supplier)-[:DELIVERED]->(l)
WHERE pr.prod_order_id IN $orders
RETURN pr.prod_order_id AS prod_order_id, l.lot_id AS lot_id, l.status AS lot_status,
       m.name AS material, m.category AS category, s.supplier_id AS supplier_id,
       s.name AS supplier
"""

MACHINES_QUERY = """
MATCH (d:Defect {defect_type: $defect_type})-[:FOUND_IN]->(i:Inspection)
WHERE i.inspected_at >= $since AND i.inspected_at <= $until
OPTIONAL MATCH (d)-[:CAUSED_BY]->(mc:Machine)-[:PART_OF]->(ln:ProductionLine)
RETURN mc.machine_id AS machine_id, ln.name AS line, count(d) AS defects
"""


def _lift_table(
    defects_by_order: dict[str, int], members: dict[str, set[str]], info: dict[str, dict]
) -> list[dict]:
    """For each candidate (lot or supplier): defects per order among the orders that
    used it, versus defects per order among all other orders. lift > 1 = suspicious."""
    all_orders = set(defects_by_order)
    total_defects = sum(defects_by_order.values())
    ranked = []
    for key, orders in members.items():
        orders &= all_orders
        if len(orders) < MIN_SUPPORT:
            continue
        with_defects = sum(defects_by_order[o] for o in orders)
        others = len(all_orders) - len(orders)
        rate_with = with_defects / len(orders)
        rate_without = (total_defects - with_defects) / others if others else 0.0
        lift = rate_with / rate_without if rate_without else float("inf")
        ranked.append(
            {
                **info[key],
                "orders_using": len(orders),
                "defects_in_those_orders": with_defects,
                "defects_per_order": round(rate_with, 2),
                "baseline_defects_per_order": round(rate_without, 2),
                "lift": round(lift, 2) if lift != float("inf") else None,
            }
        )
    return sorted(ranked, key=lambda x: (x["lift"] is not None, x["lift"] or 0), reverse=True)


def compute_root_cause(
    order_rows: list[dict], lot_rows: list[dict], machine_rows: list[dict]
) -> dict:
    defects_by_order = {r["prod_order_id"]: r["defects"] for r in order_rows}
    lot_members: dict[str, set[str]] = defaultdict(set)
    supplier_members: dict[str, set[str]] = defaultdict(set)
    lot_info: dict[str, dict] = {}
    supplier_info: dict[str, dict] = {}
    for r in lot_rows:
        lot_members[r["lot_id"]].add(r["prod_order_id"])
        supplier_members[r["supplier_id"]].add(r["prod_order_id"])
        lot_info[r["lot_id"]] = {
            "lot_id": r["lot_id"],
            "material": r["material"],
            "category": r["category"],
            "supplier": r["supplier"],
            "lot_status": r["lot_status"],
        }
        supplier_info[r["supplier_id"]] = {
            "supplier_id": r["supplier_id"],
            "supplier": r["supplier"],
        }

    attributed = [r for r in machine_rows if r["machine_id"]]
    total_attr = sum(r["defects"] for r in attributed)
    machines = sorted(
        (
            {
                "machine_id": r["machine_id"],
                "line": r["line"],
                "defects": r["defects"],
                "share_of_attributed": round(r["defects"] / total_attr, 2),
            }
            for r in attributed
        ),
        key=lambda x: x["defects"],
        reverse=True,
    )
    return {
        "inspected_orders": len(defects_by_order),
        "total_defects": sum(defects_by_order.values()),
        "suspect_lots": _lift_table(defects_by_order, lot_members, lot_info)[:5],
        "suspect_suppliers": _lift_table(defects_by_order, supplier_members, supplier_info)[:3],
        "suspect_machines": machines[:3],
        "unattributed_defects": sum(r["defects"] for r in machine_rows if not r["machine_id"]),
    }


async def defect_root_cause(defect_type: str, since: date, until: date) -> dict:
    if since > until:
        raise BadRequestError("since must be on or before until")
    params = {"defect_type": defect_type, "since": since, "until": until}
    async with graph.get_driver().session() as s:
        order_rows = [dict(r) async for r in await s.run(ORDERS_QUERY, **params)]
        orders = [r["prod_order_id"] for r in order_rows]
        lot_rows = [dict(r) async for r in await s.run(LOTS_QUERY, orders=orders)]
        machine_rows = [dict(r) async for r in await s.run(MACHINES_QUERY, **params)]
    result = compute_root_cause(order_rows, lot_rows, machine_rows)
    return {
        "defect_type": defect_type,
        "since": since.isoformat(),
        "until": until.isoformat(),
        **result,
    }

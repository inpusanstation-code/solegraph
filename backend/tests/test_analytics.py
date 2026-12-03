from datetime import date

from app.functions.analytics import compute_delay_impact, compute_root_cause


def _row(**kw):
    base = {
        "supplier": "S",
        "po_id": "PO-1",
        "promised": date(2026, 12, 6),
        "material_id": "M1",
        "material": "EVA",
        "brand": "B",
        "order_id": "CO-1",
        "due": date(2026, 12, 20),
        "model": "Shoe",
        "prod_order_id": "PRD-1",
        "start": date(2026, 12, 8),
        "end": date(2026, 12, 14),
    }
    return base | kw


def test_delay_shifts_schedule_and_flags_risk():
    [hit] = compute_delay_impact([_row()], delay_days=5)
    # arrives 12/11 instead of 12/6 -> start slips 3 days -> ends 12/17 -> 3 days slack
    assert hit["slip_days"] == 3
    assert hit["slack_days"] == 3
    assert hit["risk"] == "tight"
    [late] = compute_delay_impact([_row(due=date(2026, 12, 15))], delay_days=5)
    assert late["risk"] == "late"


def test_orders_outside_the_delay_window_are_not_affected():
    before = _row(start=date(2026, 12, 5))  # started before the delivery was even due
    after = _row(start=date(2026, 12, 20))  # starts after the delayed delivery arrives
    assert compute_delay_impact([before, after], delay_days=5) == []


def test_worst_delivery_wins_per_production_order():
    rows = [_row(po_id="PO-1"), _row(po_id="PO-2", promised=date(2026, 12, 8))]
    [hit] = compute_delay_impact(rows, delay_days=5)
    assert hit["purchase_order"] == "PO-2"


def test_root_cause_prefers_rate_over_raw_count():
    # LOT-BUSY is used everywhere so it collects many defects, but LOT-BAD's
    # orders have far more defects per order -> LOT-BAD must rank first.
    orders = [{"prod_order_id": f"P{i}", "defects": 10 if i < 3 else 1} for i in range(12)]
    lots = []
    for i in range(12):
        lots.append(_lot(f"P{i}", "LOT-BUSY", "SUP-A"))
        if i < 3:
            lots.append(_lot(f"P{i}", "LOT-BAD", "SUP-B"))
    machines = [
        {"machine_id": "M1", "line": "L", "defects": 8},
        {"machine_id": "M2", "line": "L", "defects": 2},
        {"machine_id": None, "line": None, "defects": 29},
    ]
    result = compute_root_cause(orders, lots, machines)
    assert result["suspect_lots"][0]["lot_id"] == "LOT-BAD"
    assert result["suspect_lots"][0]["lift"] == 10.0
    assert result["suspect_machines"][0] == {
        "machine_id": "M1",
        "line": "L",
        "defects": 8,
        "share_of_attributed": 0.8,
    }
    assert result["unattributed_defects"] == 29


def test_root_cause_ignores_lots_below_min_support():
    orders = [{"prod_order_id": f"P{i}", "defects": 1} for i in range(5)]
    lots = [_lot("P0", "LOT-RARE", "SUP-A")]
    assert compute_root_cause(orders, lots, [])["suspect_lots"] == []


def _lot(order, lot, supplier):
    return {
        "prod_order_id": order,
        "lot_id": lot,
        "lot_status": "available",
        "material": "x",
        "category": "adhesive",
        "supplier_id": supplier,
        "supplier": supplier,
    }

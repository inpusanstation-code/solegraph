from collections import Counter

import pytest

from app.ontology import load_ontology
from app.seed import generate as g


@pytest.fixture(scope="module")
def data():
    return g.generate(seed=42)


def test_same_seed_same_data(data):
    assert g.generate(seed=42) == data
    assert g.generate(seed=7) != data


def test_data_matches_ontology(data):
    """Every ontology property and link key exists in the generated tables,
    and every enum value in the data is one the ontology allows."""
    onto = load_ontology()
    for obj in onto.object_types:
        rows = data[obj.source]
        assert rows, obj.source
        for name, prop in obj.properties.items():
            assert name in rows[0], f"{obj.source} lacks column {name}"
            if prop.enum:
                bad = {r[name] for r in rows} - set(prop.enum)
                assert not bad, f"{obj.name}.{name} has values {bad}"
    for link in onto.link_types:
        row = data[link.source.table][0]
        assert {link.source.from_key, link.source.to_key} <= set(row), link.name


def test_primary_keys_unique(data):
    onto = load_ontology()
    for obj in onto.object_types:
        keys = [r[obj.primary_key] for r in data[obj.source]]
        dupes = [k for k, n in Counter(keys).items() if n > 1]
        assert not dupes, f"{obj.source}: {dupes[:3]}"


def test_planted_bad_lot_drives_bond_gap_defects(data):
    users = {c["prod_order_id"] for c in data["lot_consumption"] if c["lot_id"] == g.BAD_LOT_ID}
    assert len(users) >= 10
    order_of = {i["inspection_id"]: i["prod_order_id"] for i in data["inspections"]}
    bond_gaps = [d for d in data["defects"] if d["defect_type"] == "bond_gap"]
    from_bad = sum(order_of[d["inspection_id"]] in users for d in bond_gaps)
    assert from_bad / len(bond_gaps) > 0.4


def test_delay_supplier_has_open_orders_due_soon(data):
    open_pos = [
        p
        for p in data["purchase_orders"]
        if p["supplier_id"] == g.DELAY_SUPPLIER_ID and p["status"] == "open"
    ]
    assert open_pos
    assert all(p["promised_date"] > g.TODAY for p in open_pos)

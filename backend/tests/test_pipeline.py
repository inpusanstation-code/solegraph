import copy

import pytest
import yaml
from pydantic import ValidationError

from app.ontology import Ontology, load_ontology
from app.ontology.loader import DEFAULT_PATH
from app.pipeline.sync import (
    _clean,
    link_merge_cypher,
    link_select_sql,
    object_merge_cypher,
    object_select_sql,
)


@pytest.fixture(scope="module")
def onto():
    return load_ontology()


def test_object_queries(onto):
    lot = onto.object_type("MaterialLot")
    assert object_select_sql(lot) == ("SELECT lot_id, received_at, qty, status FROM material_lots")
    assert "MERGE (n:MaterialLot {lot_id: row.lot_id})" in object_merge_cypher(lot)


def test_link_queries_skip_null_keys_and_carry_properties(onto):
    consumed = next(lk for lk in onto.link_types if lk.name == "CONSUMED")
    sql = link_select_sql(consumed)
    assert "prod_order_id AS _from, lot_id AS _to, qty_used FROM lot_consumption" in sql
    assert "IS NOT NULL" in sql
    cypher = link_merge_cypher(consumed, onto)
    assert "MATCH (a:ProductionOrder {prod_order_id: row._from})" in cypher
    assert "MERGE (a)-[r:CONSUMED]->(b)" in cypher


def test_decimal_becomes_float():
    from decimal import Decimal

    assert _clean(Decimal("1.50")) == 1.5


def test_non_identifier_names_are_rejected():
    raw = yaml.safe_load(DEFAULT_PATH.read_text(encoding="utf-8"))
    data = copy.deepcopy(raw)
    data["object_types"][0]["source"] = "brands; DROP TABLE brands"
    with pytest.raises(ValidationError, match="not plain identifiers"):
        Ontology.model_validate(data)

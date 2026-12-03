import pytest

from app.actions.service import check_preconditions, planned_changes, validate_parameters
from app.errors import BadRequestError
from app.ontology import load_ontology

ONTO = load_ontology()
ACTIONS = {a.name: a for a in ONTO.action_types}


def test_parameters_are_validated_and_converted():
    action = ACTIONS["RescheduleProductionOrder"]
    params = validate_parameters(
        action,
        {
            "prod_order_id": "PRD-1",
            "planned_start": "2026-12-10",
            "planned_end": "2026-12-15",
            "reason": " material late ",
        },
    )
    assert params["reason"] == "material late"
    with pytest.raises(BadRequestError, match="required"):
        validate_parameters(action, {"prod_order_id": "PRD-1"})
    with pytest.raises(BadRequestError, match="date"):
        validate_parameters(
            action,
            {
                "prod_order_id": "P",
                "planned_start": "next week",
                "planned_end": "2026-12-15",
                "reason": "x",
            },
        )
    with pytest.raises(BadRequestError, match="no parameter"):
        validate_parameters(ACTIONS["QuarantineLot"], {"lot_id": "L", "reason": "x", "qty": 1})


def test_preconditions_explain_what_is_wrong():
    action = ACTIONS["QuarantineLot"]
    assert check_preconditions(action, {"status": "available"}) == []
    [problem] = check_preconditions(action, {"status": "quarantined"})
    assert "quarantined" in problem and "available" in problem
    assert check_preconditions(ACTIONS["HoldProductionOrder"], {"status": "done"})


def test_effects_use_constants_and_parameters():
    assert planned_changes(ACTIONS["QuarantineLot"], {"lot_id": "L"}) == {"status": "quarantined"}
    params = {"planned_start": "2026-12-10", "planned_end": "2026-12-15"}
    assert planned_changes(ACTIONS["RescheduleProductionOrder"], params) == params

import copy

import pytest
import yaml
from pydantic import ValidationError

from app.ontology import Ontology, load_ontology
from app.ontology.loader import DEFAULT_PATH


@pytest.fixture(scope="module")
def raw() -> dict:
    return yaml.safe_load(DEFAULT_PATH.read_text(encoding="utf-8"))


def test_shoe_factory_ontology_loads():
    onto = load_ontology()
    assert len(onto.object_types) == 12
    assert onto.object_type("MaterialLot").primary_key == "lot_id"
    assert {a.name for a in onto.action_types} >= {"QuarantineLot", "HoldProductionOrder"}


def _broken(raw: dict, mutate) -> str:
    data = copy.deepcopy(raw)
    mutate(data)
    with pytest.raises(ValidationError) as exc:
        Ontology.model_validate(data)
    return str(exc.value)


def test_link_to_unknown_type_is_rejected(raw):
    msg = _broken(raw, lambda d: d["link_types"][0].update({"to": "Warehouse"}))
    assert "unknown object type 'Warehouse'" in msg


def test_action_setting_disallowed_enum_value_is_rejected(raw):
    def mutate(d):
        d["action_types"][0]["effects"][0]["set"] = "destroyed"

    assert "['destroyed'] not allowed for MaterialLot.status" in _broken(raw, mutate)


def test_action_without_target_key_parameter_is_rejected(raw):
    def mutate(d):
        del d["action_types"][0]["parameters"]["lot_id"]

    assert "needs required parameter 'lot_id'" in _broken(raw, mutate)


def test_primary_key_must_be_a_property(raw):
    msg = _broken(raw, lambda d: d["object_types"][0].update({"primary_key": "nope"}))
    assert "primary_key 'nope' is not a property" in msg

import json
from copy import deepcopy
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from generator.validation.scenario import validate_scenario

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "config" / "scenarios"


@pytest.mark.parametrize("path", sorted(CONFIG.glob("*.json")))
def test_examples(path):
    if path.name == "schema.json":
        Draft202012Validator.check_schema(json.loads(path.read_text(encoding="utf-8")))
        return
    value = json.loads(path.read_text(encoding="utf-8"))
    original = deepcopy(value)
    normalized = validate_scenario(value)
    assert value == original
    assert validate_scenario(normalized) == normalized


@pytest.mark.parametrize("path", sorted((CONFIG / "invalid").glob("*.json")))
def test_invalid_examples(path):
    with pytest.raises(ValueError):
        validate_scenario(json.loads(path.read_text(encoding="utf-8")))


@pytest.mark.parametrize("value", [[], {"seed": "42"}, {"scale": "medium"},
    {"effects": {"E4": {"discount_rate": float("nan")}}},
    {"itineraries": {"occupancy_min": 1.1, "occupancy_max": .9}},
    {"quality": {"Q2": {"rate": .8, "refund_rate": .5}}}])
def test_invalid_values(value):
    with pytest.raises(ValueError):
        validate_scenario(value)


def test_default_normalization():
    normalized = validate_scenario({})
    assert normalized["seed"] == 42
    assert normalized["scale"] == "small"
    assert normalized["scenario"] == "controlled"
    assert normalized["ships"][0]["id"] == "dawn"
    assert set(normalized["effects"]) == {f"E{i}" for i in range(1, 12)}
    assert set(normalized["quality"]) == {f"Q{i}" for i in range(1, 15)}


def test_unprofitable_variant_defaults_and_validation():
    value = validate_scenario({"variant": "unprofitable_promotion"})
    assert value["effects"]["E4"]["execution_cost_cents"] == 100000
    with pytest.raises(ValueError):
        validate_scenario({"variant": "unprofitable_promotion",
                           "effects": {"E4": {"execution_cost_cents": 0}}})


def test_non_json_values():
    with pytest.raises(ValueError):
        validate_scenario({1: "invalid"})
    with pytest.raises(ValueError):
        validate_scenario({"seed": complex(1, 2)})

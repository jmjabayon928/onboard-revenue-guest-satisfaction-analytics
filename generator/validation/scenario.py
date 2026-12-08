"""Validate and normalize the public version 1 scenario contract."""
from collections.abc import Mapping
from copy import deepcopy
from datetime import date
from decimal import Decimal
import json
import math
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker


class ScenarioValidationError(ValueError):
    """Invalid scenario configuration."""


_SCHEMA = Path(__file__).resolve().parents[2] / "config" / "scenarios" / "schema.json"
_FLEET = [
    {"id": "dawn", "lower_berths": 2800, "max_capacity": 3200},
    {"id": "horizon", "lower_berths": 1600, "max_capacity": 1850},
]
_PERIODS = {
    "fixture": ("2025-06-28", "2025-07-06", "2025-08-05"),
    "small": ("2025-07-01", "2025-09-30", "2025-10-30"),
    "full": ("2023-01-01", "2025-12-31", "2026-01-30"),
}


def _defaults(value, schema):
    if isinstance(value, dict):
        for key, rule in schema.get("properties", {}).items():
            if key not in value:
                if "default" in rule:
                    value[key] = deepcopy(rule["default"])
                elif rule.get("type") == "object":
                    value[key] = {}
            if key in value:
                _defaults(value[key], rule)
    elif isinstance(value, list):
        for item in value:
            _defaults(item, schema.get("items", {}))


def _finite(value):
    if isinstance(value, float) and not math.isfinite(value):
        raise ScenarioValidationError("Non-finite numeric value")
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise ScenarioValidationError("Configuration keys must be strings")
            _finite(item)
    elif isinstance(value, list):
        for item in value:
            _finite(item)
    elif value is not None and type(value) not in (str, int, float, bool):
        raise ScenarioValidationError("Configuration must contain JSON-compatible values")


def validate_scenario(config):
    """Return a new JSON-compatible mapping; reject invalid values with ValueError."""
    if not isinstance(config, Mapping):
        raise ScenarioValidationError("Scenario must be a mapping")
    result = deepcopy(dict(config))
    _finite(result)
    schema = json.loads(_SCHEMA.read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    errors = sorted(validator.iter_errors(result), key=lambda e: list(map(str, e.path)))
    if errors:
        raise ScenarioValidationError(f"{errors[0].json_path}: {errors[0].message}")
    scale = result.get("scale", "small")
    for key, value in zip(("reporting_start", "reporting_end", "cutoff"), _PERIODS[scale]):
        result.setdefault(key, value)
    result.setdefault("ships", deepcopy(_FLEET if scale == "full" else _FLEET[:1]))
    result.setdefault("scenario", "fixture" if scale == "fixture" else "controlled")
    result.setdefault("itineraries", {}).setdefault("alaska", scale == "full")
    if result.get("variant") == "unprofitable_promotion":
        result.setdefault("effects", {}).setdefault("E4", {}).setdefault(
            "execution_cost_cents", 100000
        )
    _defaults(result, schema)
    errors = list(validator.iter_errors(result))
    if errors:
        raise ScenarioValidationError(f"{errors[0].json_path}: {errors[0].message}")
    start, end, cutoff = (date.fromisoformat(result[k]) for k in
                          ("reporting_start", "reporting_end", "cutoff"))
    if not start <= end <= cutoff:
        raise ScenarioValidationError("Require reporting_start <= reporting_end <= cutoff")
    if (scale == "fixture") != (result["scenario"] == "fixture"):
        raise ScenarioValidationError("Fixture scale and scenario must be paired")
    variant = result["variant"]
    if variant != "standard" and result["scenario"] != "controlled":
        raise ScenarioValidationError("Variants require controlled scenario")
    ships = result["ships"]
    if scale != "fixture" and len(ships) != (2 if scale == "full" else 1):
        raise ScenarioValidationError("Fleet size must match scale")
    if len({s["id"] for s in ships}) != len(ships):
        raise ScenarioValidationError("Duplicate ship identifier")
    itinerary = result["itineraries"]
    if not any(itinerary[k] for k in ("caribbean", "bahamas", "alaska")):
        raise ScenarioValidationError("At least one itinerary must be enabled")
    if itinerary["alaska"] and not any(s["id"] == "horizon" for s in ships):
        raise ScenarioValidationError("Alaska requires Horizon")
    if itinerary["alaska"] and not (itinerary["caribbean"] or itinerary["bahamas"]):
        raise ScenarioValidationError("Alaska-only scheduling is not supported")
    if itinerary["occupancy_min"] > itinerary["occupancy_max"]:
        raise ScenarioValidationError("Occupancy minimum exceeds maximum")
    for ship in ships:
        if ship["max_capacity"] < ship["lower_berths"]:
            raise ScenarioValidationError("Physical capacity is below lower berths")
        if itinerary["occupancy_max"] * ship["lower_berths"] > ship["max_capacity"]:
            raise ScenarioValidationError("Occupancy exceeds physical capacity")
    quality = result["quality"]
    if quality["Q2"]["rate"] + quality["Q2"]["refund_rate"] > 1:
        raise ScenarioValidationError("Void and refund shares exceed original sales")
    if variant == "unprofitable_promotion":
        hh = {key: Decimal(str(value)) for key, value in result["effects"]["E4"].items()}
        window = hh["window_baseline_units"]
        adjacent = hh["adjacent_baseline_units"]
        wp, ap = hh["window_price_cents"], hh["adjacent_price_cents"]
        treated_window = window * hh["window_volume_multiplier"]
        treated_adjacent = adjacent * hh["adjacent_volume_multiplier"]
        revenue_delta = (
            treated_window * wp * (1 - hh["discount_rate"])
            + treated_adjacent * ap - window * wp - adjacent * ap
        )
        cost_delta = (
            treated_window + treated_adjacent - window - adjacent
        ) * hh["variable_cost_cents"]
        if revenue_delta - cost_delta - hh["execution_cost_cents"] >= 0:
            raise ScenarioValidationError(
                "Unprofitable promotion requires negative expected E4 full-scope margin"
            )
    return result

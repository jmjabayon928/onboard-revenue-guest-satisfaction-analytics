"""Cross-check the versioned contract inventories and policy metadata."""
import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[2]


def load(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


SOURCES = load("config/contracts/sources.json")["entities"]
WAREHOUSE = load("config/contracts/warehouse.json")
METRICS = load("config/metric_registry/metrics.json")
EFFECTS = load("config/contracts/effects.json")
QUALITY = load("config/contracts/quality.json")
SCENARIO = load("config/scenarios/schema.json")
EXPECTED_SOURCES = {
    "ships", "itineraries", "sailings", "itinerary_days", "guests",
    "guest_loyalty_history", "guest_sailings", "venues", "products",
    "venue_operational_events", "transactions", "campaigns", "promotions",
    "promotion_instances", "promotion_eligibility", "experiment_assignments",
    "campaign_exposures", "promotion_redemptions", "campaign_costs", "surveys",
    "venue_ratings", "budget",
}
EXPECTED_FACTS = {
    "fct_transaction_line", "fct_sailing_day", "fct_guest_cruise_day",
    "fct_guest_sailing", "fct_survey_response", "fct_venue_rating",
    "fct_budget_allocated", "fct_campaign_exposure", "fct_promotion_evaluation",
}
EXPECTED_METRICS = {
    "gross_sales", "discount_amount", "sales_after_discounts", "refund_amount",
    "net_revenue", "tax_collected", "cogs", "gross_profit",
    "contribution_margin", "contribution_margin_pct", "pcd", "apcd",
    "occupancy_pct", "revenue_per_pcd", "revenue_per_apcd", "penetration",
    "atv", "spend_per_spender", "revenue_vs_budget_pct", "revenue_yoy_pct",
    "campaign_reach", "exposure_rate", "engagement_rate", "redemption_rate",
    "conversion_rate", "incremental_conversion", "incremental_conversion_count",
    "cross_sell_rate", "precruise_purchase_rate", "promotion_window_uplift_pct",
    "cannibalisation", "incremental_net_revenue", "incremental_contribution_margin",
    "campaign_roi", "nps", "csat_avg", "csat_top2_pct", "survey_response_rate",
}


def test_inventory():
    assert set(SOURCES) == EXPECTED_SOURCES
    assert set(WAREHOUSE["facts"]) == EXPECTED_FACTS
    assert len(METRICS["metrics"]) == len(EXPECTED_METRICS)
    assert {m["id"] for m in METRICS["metrics"]} == EXPECTED_METRICS


@pytest.mark.parametrize("name", sorted(EXPECTED_SOURCES))
def test_source_schema(name):
    contract = SOURCES[name]
    schema = load(f"ingestion/schemas/{name}.json")
    Draft202012Validator.check_schema(schema)
    assert set(contract["primary_key"]) <= set(contract["fields"])
    assert set(contract["fields"]) == set(schema["properties"]) == set(schema["required"])
    assert set(contract["raw_identity"]) == {"batch_id", "source_row_number"}
    assert schema["additionalProperties"] is False
    for key, field in contract["fields"].items():
        expected = [field["type"], "null"] if field["nullable"] else field["type"]
        assert schema["properties"][key]["type"] == expected


def test_manifest_schema():
    schema = load("ingestion/schemas/manifest.json")
    Draft202012Validator.check_schema(schema)
    assert set(schema["properties"]["files"]["items"]["properties"]["entity"]["enum"]) == (
        EXPECTED_SOURCES
    )


def test_structural_schema_preserves_business_defects():
    schema = load("ingestion/schemas/surveys.json")
    row = {
        "response_id": "r1", "guest_id": "orphan", "sailing_id": "s1",
        "recommendation_score": 11, "overall_csat": 0,
        "received_at": "2025-07-01T00:00:00Z", "source_system": "survey",
        "batch_id": "b1", "source_row_number": 1, "schema_version": "1.0",
    }
    validator = Draft202012Validator(schema)
    assert validator.is_valid(row)
    assert validator.is_valid(dict(row, source_row_number=2))
    assert not validator.is_valid(dict(row, new_field="drift"))


@pytest.mark.parametrize("name", sorted(EXPECTED_FACTS))
def test_fact_contract(name):
    fact = WAREHOUSE["facts"][name]
    assert fact["primary_key"]
    for key in fact["primary_key"]:
        assert key in fact["fields"]
        assert not fact["fields"][key]["nullable"]
    assert fact["grain"] and fact["invariants"] and fact["row_count_expectation"]
    for relation in fact["relationships"]:
        assert relation["field"] in fact["fields"]
        assert relation["dimension"] in WAREHOUSE["dimensions"]
        assert relation["cardinality"] == "many-to-one"


@pytest.mark.parametrize("metric", METRICS["metrics"], ids=lambda m: m["id"])
def test_metric_contract(metric):
    required = {
        "id", "version", "business_definition", "formula", "numerator",
        "denominator", "valid_grain", "date_role", "currency_or_unit",
        "filter_compatibility", "null_zero_behavior", "owner", "non_additive",
    }
    assert required <= set(metric)
    assert all(metric[key] for key in required - {"denominator"})
    assert f'`{metric["id"]}`' in (ROOT / "docs/metrics.md").read_text(encoding="utf-8")


def test_effects_and_quality():
    assert {e["id"] for e in EFFECTS["effects"]} == {f"E{i}" for i in range(1, 12)}
    assert {q["id"] for q in QUALITY["rules"]} == {f"Q{i}" for i in range(1, 15)}
    assert set(SCENARIO["properties"]["effects"]["properties"]) == {
        e["id"] for e in EFFECTS["effects"]
    }
    assert set(SCENARIO["properties"]["quality"]["properties"]) == {
        q["id"] for q in QUALITY["rules"]
    }
    assert set(EFFECTS["mandatory_rediscovery"]) == {"E1", "E4", "E5", "E9", "E10", "E11"}
    for effect in EFFECTS["effects"]:
        assert effect["generator_validation_required"]
        assert all(effect[k] for k in (
            "population", "design", "estimand", "target", "tolerance", "seed_set",
            "minimum_sample", "uncertainty", "diagnostics", "acceptance",
        ))
    for quality in QUALITY["rules"]:
        assert all(quality[k] for k in (
            "scope", "detection", "treatment", "evidence", "injection_config",
            "blocking", "acceptance_test",
        ))


def test_happy_hour_arithmetic():
    from fractions import Fraction

    calibration = EFFECTS["happy_hour_arithmetic"]
    base = 100 * 1000 + 50 * 1000
    observed = 135 * 1000 * (1 - Fraction(1, 18)) + 45 * 1000
    assert observed == calibration["expected_total_cents"]
    assert base == calibration["baseline_total_cents"]
    assert (observed - base) / base == Fraction(15, 100)


def test_budget_pcd_scd2():
    assert WAREHOUSE["facts"]["fct_budget_allocated"]["primary_key"] == [
        "sailing_key", "date_key", "revenue_center_key", "budget_version_key"
    ]
    assert "month" in WAREHOUSE["supporting_views"]["int_budget_monthly_source"]["grain"]
    assert "planned PCD" in WAREHOUSE["rules"]["budget"]
    assert "zero" in WAREHOUSE["facts"]["fct_guest_cruise_day"]["invariants"]
    assert "no overlaps" in WAREHOUSE["rules"]["scd2"]
    assert "guest_key" not in WAREHOUSE["supporting_views"]["mart_bi_pcd_aggregate"]["grain"]


@pytest.mark.parametrize("number", range(2, 9))
def test_adr(number):
    path = ROOT / f"docs/decisions/ADR-{number:03d}.md"
    content = path.read_text(encoding="utf-8")
    for section in ("Decision", "Alternatives considered", "Consequences", "Acceptance tests"):
        assert f"## {section}" in content


def test_adr_inventory_compatible():
    names = {p.name for p in (ROOT / "docs/decisions").glob("ADR-*.md")}
    required = {f"ADR-{i:03d}.md" for i in range(2, 9)}
    # The standalone contracts branch does not own ADR-001.
    assert required <= names
    assert len(names - required) <= 1
    assert all(name.startswith("ADR-001") for name in names - required)

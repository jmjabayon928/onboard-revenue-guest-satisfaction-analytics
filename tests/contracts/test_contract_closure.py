"""Cross-registry checks for financial and segment contract closure."""
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def load(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


W = load("config/contracts/warehouse.json")
S = load("config/contracts/sources.json")["entities"]["transactions"]
P = S["financial_event_policy"]
M = load("config/metric_registry/metrics.json")
SEGMENTS = {
    "cabin_category_key": "cabin_category",
    "embark_loyalty_tier_key": "loyalty_tier",
    "party_type_key": "party_type",
    "channel_key": "channel",
}


@pytest.mark.parametrize("fact", [
    "fct_guest_sailing", "fct_survey_response", "fct_venue_rating",
])
def test_survey_segment_relationships(fact):
    contract = W["facts"][fact]
    for field, dimension in SEGMENTS.items():
        assert not contract["fields"][field]["nullable"]
        assert [r for r in contract["relationships"] if r["field"] == field] == [
            {"field": field, "dimension": dimension, "cardinality": "many-to-one"}
        ]
    assert len(W["facts"]) == 9


def test_response_and_venue_grains_and_scope():
    assert W["facts"]["fct_survey_response"]["primary_key"] == ["response_id"]
    assert W["facts"]["fct_venue_rating"]["primary_key"] == ["response_id", "venue_key"]
    assert W["facts"]["fct_guest_sailing"]["primary_key"] == ["guest_key", "sailing_key"]
    scope = W["rules"]["survey_segmentation"]
    assert scope["segment_keys"] == SEGMENTS
    assert "venue" in scope["overall_unsupported"]
    assert "no fact-to-fact BI relationship" in scope["relationships"]
    for metric in M["metrics"]:
        if metric["id"] in {"nps", "csat_avg", "csat_top2_pct", "survey_response_rate"}:
            assert all(x in metric["filter_compatibility"] for x in (
                "cabin category", "embarkation loyalty tier", "party type",
                "booking channel", "Blank under venue",
            ))


def test_dimension_dictionary_matches_all_fields():
    dictionary = (ROOT / "docs/data_dictionary.md").read_text(encoding="utf-8")
    section = dictionary.split("## Conformed dimensions (19)")[1].split(
        "## Publication rules"
    )[0]
    lines = dict(re.findall(r"^- (\w+): ([^\n]+)\.$", section, re.M))
    assert len(W["dimensions"]) == len(lines) == 19
    for name, dimension in W["dimensions"].items():
        assert lines[name].split(", ") == list(dimension["fields"])
    assert W["dimensions"]["guest_version"]["fields"]["loyalty_tier_key"]
    assert "embark_loyalty_tier_key" in W["supporting_views"]["mart_bi_pcd_aggregate"]["grain"]


def test_financial_applicability_and_projection():
    for event_type, policy in P["event_fields"].items():
        for group in ("required_nonnull", "required_null", "zero",
                      "positive", "nonnegative", "nonpositive", "signed"):
            assert set(policy.get(group, [])) <= set(S["fields"])
        for field in policy["required_null"]:
            assert S["fields"][field]["nullable"]
        if event_type != "sale":
            assert {"quantity", "unit_price", "unit_cost"} <= set(policy["required_null"])
    assert set(P["amounts"]["money_unit_fields"]) == {
        name for name, field in S["fields"].items() if field["logical_type"] == "money"
    }
    projection = P["mart_projection"]
    assert projection["refund"]["refund_amount"] == "source refund_amount"
    assert projection["adjustment"]["net_adjustment"] == "source net_adjustment"
    assert projection["refund"]["recognized_cogs"] == "source cogs_delta"
    assert projection["net_revenue"] == (
        "gross_sales - discount_amount - refund_amount + net_adjustment"
    )
    tx = W["facts"]["fct_transaction_line"]
    assert tx["primary_key"] == ["event_id"]
    assert tx["fields"]["quantity"]["nullable"]
    assert tx["fields"]["unit_price"]["nullable"]
    assert tx["fields"]["receipt_id"]["nullable"]
    assert tx["fields"]["purchase_date_key"]["nullable"]

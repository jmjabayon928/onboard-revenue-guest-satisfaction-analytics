from decimal import Decimal

import pandas as pd
import pytest

from analysis.marketing_forecast import measurement
from analysis.marketing_forecast.coverage import (
    ELIGIBLE, FULL, STRUCTURAL, VERIFIED, annotate_inventory, support_summary,
)
from analysis.marketing_forecast.measurement import evaluate_measurements
from test_measurement import fixture


def spa():
    frame, inventory = fixture("E5")
    frame["placebo_preassignment_complete"] = frame.component_type.eq("placebo")
    frame["placebo_untreated_complete"] = frame.component_type.eq("placebo")
    evidence = inventory[["instance_id"]].assign(preperiod_status=VERIFIED)
    return frame, inventory, evidence


def mark_structural(frame, evidence, ids):
    evidence.loc[evidence.instance_id.isin(ids), "preperiod_status"] = STRUCTURAL
    mask = frame.instance_id.isin(ids) & frame.component_type.eq("placebo")
    frame.loc[mask, ["measurement_complete", "placebo_preassignment_complete",
                     "placebo_untreated_complete"]] = False
    for name in ("paid_receipts", "paid_bookings", "paid_purchases", "paid_units",
                 "net_revenue", "discounted_sales", "off_rate_sales"):
        frame[name] = frame[name].astype(object)
        frame.loc[mask, name] = None


def pick(result, component="placebo", scope=ELIGIBLE, outcome="paid_bookings"):
    return result[(result.scope_level == "fleet") & (result.component_type == component)
                  & (result.estimand_scope == scope) & (result.outcome == outcome)].iloc[0]


def test_structural_preperiod_exclusion_preserves_full_window_and_exact_contrast():
    original, inventory, evidence = spa()
    reference = evaluate_measurements(original, inventory)
    second = original.copy()
    second_inventory = inventory.copy()
    second_evidence = evidence.copy()
    for frame in (second, second_inventory, second_evidence):
        frame["instance_id"] = "bahamas-" + frame.instance_id
    second["sailing_key"] = "bahamas-" + second.sailing_key
    second["itinerary_id"] = "bahamas"
    mark_structural(second, second_evidence, second_evidence.instance_id)
    frame = pd.concat([original, second], ignore_index=True)
    inventory = pd.concat([inventory, second_inventory], ignore_index=True)
    evidence = pd.concat([evidence, second_evidence], ignore_index=True)
    result = evaluate_measurements(frame, inventory, preperiod_evidence=evidence)

    full = pick(result, scope=FULL)
    eligible = pick(result)
    assert full.measurement_rows == full.full_placebo_rows == full.expected_placebo_rows == 96
    assert full.covered_rows == full.full_placebo_covered_rows == 48
    assert full.structurally_unavailable_rows == 48
    assert full.eligible_preperiod_rows == full.eligible_preperiod_covered_rows == 48
    assert full.unverified_preperiod_rows == full.unexpected_incomplete_rows == 0
    assert full.status == "measurement_incomplete" and pd.isna(full.estimate)
    assert eligible.measurement_rows == 48 and eligible.covered_rows == 48
    assert eligible.status == "supported"
    expected = pick(reference, scope=FULL)
    for name in ("observed", "counterfactual", "estimate", "lower", "upper"):
        assert eligible[name] == expected[name]
    window = pick(result, component="window", scope=FULL)
    assert window.measurement_rows == 96
    assert window.treated_eligible_assignments == 9600
    assert window.control_eligible_assignments == 4800
    assert window.estimate == Decimal("1.2")
    assert not result.duplicated(["scope_level", "ship_key", "promotion_key", "campaign_key",
                                  "component_type", "estimand_scope", "estimand", "outcome"]).any()


@pytest.mark.parametrize("defect", ["missing_flag", "unverified", "missing_partner",
                                    "contradictory_structural"])
def test_unexpected_preperiod_evidence_is_never_selected_away(defect):
    frame, inventory, evidence = spa()
    mask = frame.instance_id.eq("i0") & frame.component_type.eq("placebo")
    if defect == "missing_flag":
        frame.loc[mask, "placebo_untreated_complete"] = False
    elif defect == "unverified":
        evidence.loc[evidence.instance_id.eq("i0"), "preperiod_status"] = "unverified_preperiod"
    elif defect == "missing_partner":
        frame = frame.loc[~mask]
    else:
        evidence.loc[evidence.instance_id.eq("i0"), "preperiod_status"] = STRUCTURAL
    result = evaluate_measurements(frame, inventory, preperiod_evidence=evidence)
    row = pick(result)
    assert row.status == "unexpected_preperiod_evidence_missing"
    assert pd.isna(row.estimate)
    assert row.unexpected_incomplete_rows > 0 or row.placebo_population_mismatch_instances > 0
    assert pick(result, component="window", scope=FULL).measurement_rows == 48
    assert pick(result, component="window", scope=FULL).estimate == Decimal("1.2")


def test_no_eligible_preperiod_and_postrestriction_support():
    frame, inventory, evidence = spa()
    mark_structural(frame, evidence, ["i0", "i24"])
    row = pick(evaluate_measurements(frame, inventory, preperiod_evidence=evidence))
    assert row.status == "insufficient_independent_support"
    assert row.treatment_sailings == row.control_sailings == 23
    assert pd.isna(row.estimate)
    mark_structural(frame, evidence, evidence.instance_id)
    row = pick(evaluate_measurements(frame, inventory, preperiod_evidence=evidence))
    assert row.status == "no_eligible_preperiod"
    assert row.measurement_rows == 0 and pd.isna(row.estimate)


def test_capacity_counts_do_not_remove_assignments():
    frame, inventory, evidence = spa()
    frame["capacity_adequate"] = frame.capacity_adequate.astype(object)
    frame.loc[frame.instance_id.eq("i0"), "capacity_adequate"] = False
    frame.loc[frame.instance_id.eq("i1"), "capacity_adequate"] = None
    result = evaluate_measurements(frame, inventory, preperiod_evidence=evidence)
    window = pick(result, component="window", scope=FULL)
    assert window.capacity_status == "mixed_missing_and_constrained"
    assert window.adequate_capacity_instances == 46
    assert window.constrained_capacity_instances == window.missing_capacity_instances == 1
    assert window.status == "capacity_not_demonstrated" and pd.isna(window.estimate)
    assert window.measurement_rows == 48 and window.treated_eligible_assignments == 4800


def test_e4_scarce_strata_preserve_full_inventory_rejection():
    frame, inventory = fixture("E4")
    inventory["minimum_control_units"] = 24
    inventory["minimum_control_sailings"] = 24
    inventory.loc[:1, "comparison_supported"] = False
    inventory.loc[:1, "comparison_status"] = "unsupported"
    for field in ("minimum_control_units", "minimum_control_sailings"):
        inventory[field] = inventory[field].astype(object)
        inventory.loc[0, field] = None
        inventory.loc[1, field] = 1
    reasons = annotate_inventory(inventory).support_failure_reason
    assert reasons.iloc[:2].tolist() == ["no_recorded_matching_control_support",
                                        "recorded_control_minimum_below_two"]
    counts = support_summary(inventory)
    assert counts["supported_treatment_instances"] == 22
    assert counts["unsupported_treatment_instances"] == 2
    result = evaluate_measurements(frame, inventory)
    assert result.status.eq("warehouse_scope_unsupported").all()
    assert result.estimate.isna().all()
    assert result.unsupported_no_control_evidence_instances.eq(1).all()
    assert result.unsupported_insufficient_control_instances.eq(1).all()


def test_full_coverage_only_and_no_repeated_matching_or_bootstrap(monkeypatch):
    frame, inventory, evidence = spa()
    original_prepare, original_contrast = measurement._prepare, measurement._contrast
    matched = []
    contrasts = []

    def prepare(part):
        matched.append(len(part))
        return original_prepare(part)

    def contrast(part, outcome, **kwargs):
        contrasts.append((part.component_type.iloc[0], outcome))
        return original_contrast(part, outcome, **kwargs)

    monkeypatch.setattr(measurement, "_prepare", prepare)
    monkeypatch.setattr(measurement, "_contrast", contrast)
    result = evaluate_measurements(frame, inventory, preperiod_evidence=evidence)
    assert matched == [96]
    assert len(contrasts) == 8
    assert contrasts.count(("placebo", "paid_bookings")) == 2
    assert pick(result, scope=FULL).status == "coverage_only"
    assert pd.isna(pick(result, scope=FULL).estimate)
    assert pick(result).estimate == Decimal(1)

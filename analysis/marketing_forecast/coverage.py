"""Outcome-independent preperiod eligibility and explicit support diagnostics."""
import pandas as pd

SUPPORT_FIELDS = (
    "supported_treatment_instances", "unsupported_treatment_instances",
    "unsupported_no_control_evidence_instances", "unsupported_insufficient_control_instances",
    "unsupported_other_instances", "no_eligible_instances",
)
CAPACITY_FIELDS = ("adequate_capacity_instances", "constrained_capacity_instances",
                   "missing_capacity_instances")
COVERAGE_FIELDS = (
    "full_placebo_rows", "full_placebo_covered_rows", "expected_placebo_rows",
    "structurally_unavailable_rows", "eligible_preperiod_rows",
    "eligible_preperiod_covered_rows", "unverified_preperiod_rows",
    "unexpected_incomplete_rows", "placebo_population_mismatch_instances",
)
FULL = "full_assignment_population"
ELIGIBLE = "eligible_preperiod_population"
STRUCTURAL = "structurally_unavailable"
VERIFIED = "eligible_preperiod"


def annotate_inventory(inventory):
    result = inventory.copy()
    status = result.comparison_status.astype(object)
    failed = status.eq("unsupported")
    units = result.get("minimum_control_units", pd.Series(None, index=result.index, dtype=object))
    sailings = result.get("minimum_control_sailings", pd.Series(None, index=result.index, dtype=object))
    # SQL MIN ignores NULL: these are recorded minimum-support diagnostics,
    # not a claim to reconstruct every individual failed component.
    result["support_failure_reason"] = status.where(~failed, "other_or_unresolved_support_failure")
    no_evidence = failed & (units.isna() | units.eq(0)) & (sailings.isna() | sailings.eq(0))
    # Only interpret missing minima when the published evidence fields exist.
    if {"minimum_control_units", "minimum_control_sailings"} <= set(result):
        result.loc[no_evidence, "support_failure_reason"] = "no_recorded_matching_control_support"
    scarce = failed & ~no_evidence & (units.lt(2).fillna(False) | sailings.lt(2).fillna(False))
    # A guest design may legitimately have one control sailing. Do not infer
    # its assignment type from the inventory alone; label the recorded minima.
    result.loc[scarce, "support_failure_reason"] = "recorded_control_minimum_below_two"
    return result


def support_summary(inventory):
    inv = annotate_inventory(inventory)
    status = inv.comparison_status
    reason = inv.support_failure_reason
    failed = status.eq("unsupported")
    none = reason.eq("no_recorded_matching_control_support")
    scarce = reason.eq("recorded_control_minimum_below_two")
    return dict(zip(SUPPORT_FIELDS, map(int, (
        status.eq("supported").sum(), failed.sum(), (failed & none).sum(),
        (failed & scarce).sum(), (failed & ~none & ~scarce).sum(),
        status.eq("no_eligible_units").sum(),
    )), strict=True))


def capacity_summary(instances):
    # Capacity is instance-level evidence, not a row-level booking count.
    values = instances.capacity_adequate
    counts = dict(zip(CAPACITY_FIELDS, map(int, (
        values.eq(True).fillna(False).sum(), values.eq(False).fillna(False).sum(),
        values.isna().sum(),
    )), strict=True))
    if instances.empty:
        status = "missing"
    elif counts["missing_capacity_instances"] and counts["constrained_capacity_instances"]:
        status = "mixed_missing_and_constrained"
    elif counts["missing_capacity_instances"]:
        status = "missing"
    elif counts["constrained_capacity_instances"]:
        status = "constrained"
    else:
        status = "adequate"
    return status, counts


def preperiod_sets(evidence):
    if evidence.instance_id.duplicated().any():
        raise ValueError("Duplicate preperiod instance evidence")
    return (set(evidence.loc[evidence.preperiod_status.eq(STRUCTURAL), "instance_id"]),
            set(evidence.loc[evidence.preperiod_status.eq(VERIFIED), "instance_id"]))


def population_mismatches(measurements):
    """One narrow exact unit-key audit per campaign, before any matching."""
    scope = measurements.loc[
        measurements.effect_code.eq("E5")
        & measurements.component_type.isin(["window", "placebo"]),
        ["instance_id", "evaluation_unit_id", "arm", "component_type"],
    ]
    keys = ["instance_id", "evaluation_unit_id", "arm"]
    counts = scope.groupby(keys, observed=True, dropna=False).component_type.agg(["size", "nunique"])
    invalid = counts["size"].ne(2) | counts["nunique"].ne(2)
    return set(counts[invalid].index.get_level_values("instance_id"))


def placebo_coverage(part, window, structural, verified, mismatches):
    structural_mask = part.instance_id.isin(structural)
    verified_mask = part.instance_id.isin(verified)
    complete = part.measurement_complete.eq(True).fillna(False)
    proven = complete & part.placebo_preassignment_complete.eq(True).fillna(False)
    proven &= part.placebo_untreated_complete.eq(True).fillna(False)
    # Complete mart evidence contradicting a structural exclusion is not
    # discarded silently. It blocks the restricted estimate pending review.
    unexpected = (~structural_mask & (~verified_mask | ~proven)) | (structural_mask & complete)
    return {
        "full_placebo_rows": len(part),
        "full_placebo_covered_rows": int(complete.sum()),
        "expected_placebo_rows": len(window),
        "structurally_unavailable_rows": int(structural_mask.sum()),
        "eligible_preperiod_rows": int(verified_mask.sum()),
        "eligible_preperiod_covered_rows": int((verified_mask & proven).sum()),
        "unverified_preperiod_rows": int((~structural_mask & ~verified_mask).sum()),
        "unexpected_incomplete_rows": int(unexpected.sum()),
        "placebo_population_mismatch_instances": len(mismatches),
    }

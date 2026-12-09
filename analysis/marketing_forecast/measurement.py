"""Prespecified E4/E5 measurement contrasts; no generator truth inputs."""
from decimal import Decimal
from itertools import chain

import numpy as np
import pandas as pd

from analysis.marketing_forecast.coverage import (
    CAPACITY_FIELDS, COVERAGE_FIELDS, ELIGIBLE, FULL, SUPPORT_FIELDS, capacity_summary,
    placebo_coverage, population_mismatches, preperiod_sets, support_summary,
)
from analysis.marketing_forecast.performance import bootstrap_draws, linearized_contrast, scope_groups
from analysis.marketing_forecast.promotion import (
    BOOTSTRAP_REPLICATES, INFERENCE_SEED, SCOPE, STRATA, _matched, _select_instances,
    _support_matched, money,
)

MIN_RECEIPTS = 200


def _bounds(scores, center):
    """Bootstrap linearized whole-cluster scores (sailing plus repeated guest)."""
    draws = bootstrap_draws(scores, replicates=BOOTSTRAP_REPLICATES, seed=INFERENCE_SEED)
    return tuple(float(center + x) for x in np.quantile(draws, [0.025, 0.975]))


def _prepare(frame):
    # Match before inspecting measurement completeness; missing control evidence
    # is not allowed to disappear through the ordinary observation filter.
    frame = frame.copy(deep=False)
    frame["window_attribution_complete"] = True
    return _matched(frame)


def _contrast(frame, outcome, *, per_guest=False, as_ratio=True, interval=True):
    return linearized_contrast(frame, STRATA, outcome, per_guest=per_guest,
                               as_ratio=as_ratio, money=money, bounds=_bounds,
                               interval=interval)


def _gate(frame, *, receipt_gate=False, support=None):
    if frame.empty or not frame.measurement_complete.eq(True).all():
        return "measurement_incomplete"
    if not frame.design_window_valid.eq(True).all():
        return "invalid_design_window"
    if support is None:
        support = _support_matched(frame)[0]
    if not frame.assignment_method.eq("randomized").all() or not support:
        return "insufficient_independent_support"
    if receipt_gate:
        counts = frame.groupby("arm", observed=True).paid_receipts.sum()
        if min(counts.get("treatment", 0), counts.get("control", 0)) < MIN_RECEIPTS:
            return "insufficient_paid_receipts"
        baseline = _contrast(frame, "paid_receipts", interval=False)
        if baseline is None or baseline["counterfactual"] < MIN_RECEIPTS:
            return "insufficient_matched_baseline_receipts"
    return "supported"


def evaluate_measurements(measurements, inventory, *, preperiod_evidence=None):
    """Separate ship and fleet outputs. Missing treatment inventory blocks scope."""
    if measurements.duplicated(["instance_id", "evaluation_unit_id", "component_id"]).any():
        raise ValueError("Duplicate promotion measurement unit")
    rows = []
    structural, verified, mismatches = set(), set(), set()
    if preperiod_evidence is not None:
        structural, verified = preperiod_sets(preperiod_evidence)
        mismatches = population_mismatches(measurements)
    # Retain only the compact original inventory for missing-instance gates.
    # Matching can be reused because each stratum includes all scope keys.
    manifest = measurements[[*SCOPE, "instance_id", "effect_code"]].drop_duplicates()
    if not measurements.empty:
        measurements = _prepare(measurements)
    scopes = chain(
        ((SCOPE, k, g, "ship") for k, g in scope_groups(manifest, SCOPE)),
        ((SCOPE[1:], k, g, "fleet") for k, g in scope_groups(manifest, SCOPE[1:])),
    )
    for cols, keys, scope, level in scopes:
        group = _select_instances(measurements, scope.instance_id.unique())
        key = dict(zip(cols, keys, strict=True))
        key.update(scope_level=level, ship_key=key.get("ship_key"))
        inv = inventory
        for col in cols:
            inv = inv[inv[col].eq(key[col])]
        required = inv[~inv.comparison_status.eq("control_only")]
        valid_inventory = (not required.empty and required.comparison_supported.all()
                           and set(required.instance_id) <= set(scope.instance_id))
        e4 = scope.effect_code.eq("E4").all()
        scoped_support = support_summary(inv)
        explicit_placebo = not e4 and preperiod_evidence is not None
        if e4:
            specs = [(component, outcome, False, True) for component in ("window", "adjacent")
                     for outcome in ("paid_units", "paid_purchases", "paid_receipts")]
            specs += [("two_window", "net_revenue", False, False),
                      ("two_window", "net_revenue", False, True),
                      ("placebo", "net_revenue", False, False),
                      ("placebo", "paid_units", False, True)]
        else:
            specs = [("window", "paid_bookings", True, True),
                     ("window", "net_revenue", True, True),
                     ("placebo", "paid_bookings", True, True),
                     ("placebo", "net_revenue", True, False)]
        specs = [(*spec, FULL) for spec in specs]
        if explicit_placebo:
            specs += [(*spec[:4], ELIGIBLE) for spec in specs if spec[0] == "placebo"]
        previous_component = None
        component_gates = {}
        coverage = {}
        for component, outcome, per_guest, as_ratio, estimand_scope in specs:
            component_key = (component, estimand_scope)
            if component_key != previous_component:
                restricted_placebo = (explicit_placebo and component == "placebo"
                                      and estimand_scope == ELIGIBLE)
                # Reuse the full placebo frame when there are no exclusions;
                # otherwise filter it directly, not a second full-size copy.
                exclusions = structural & set(scope.instance_id) if restricted_placebo else set()
                if not restricted_placebo:
                    part = group[group.component_type.isin(["window", "adjacent"])] if (
                        component == "two_window") else group[group.component_type.eq(component)]
                elif exclusions:
                    part = _prepare(part.loc[~part.instance_id.isin(exclusions)])
                required_scope = required
                scope_valid = valid_inventory
                if explicit_placebo and component == "placebo":
                    if estimand_scope == FULL:
                        window = group.loc[group.component_type.eq("window"), ["instance_id"]]
                        coverage = placebo_coverage(
                            part, window, structural, verified,
                            mismatches & set(scope.instance_id),
                        )
                    else:
                        # Structural exclusions use itinerary evidence only. Rematch
                        # after restriction, since excluded treatments may leave
                        # controls outside the contributing strata.
                        required_scope = required.loc[~required.instance_id.isin(structural)]
                        scope_valid = (not required_scope.empty
                                       and required_scope.comparison_supported.all()
                                       and set(required_scope.instance_id) <= set(scope.instance_id))
                if not restricted_placebo or exclusions:
                    support, nt, nc, gt, gc = _support_matched(part)
                gate = "supported" if scope_valid else "warehouse_scope_unsupported"
                if explicit_placebo and component == "placebo" and estimand_scope == ELIGIBLE:
                    if (coverage["unexpected_incomplete_rows"]
                            or mismatches & (set(scope.instance_id) - structural)):
                        gate = "unexpected_preperiod_evidence_missing"
                    elif part.empty and required_scope.empty:
                        gate = "no_eligible_preperiod"
                if gate == "supported":
                    if component == "two_window":
                        for c in ("window", "adjacent"):
                            gate = component_gates[c]
                            if gate != "supported":
                                break
                    else:
                        gate = _gate(part, receipt_gate=e4 and component != "placebo", support=support)
                        # Cache the component gate before the scope-specific inventory check.
                        component_gates[component] = gate
                if gate == "supported":
                    if not set(required_scope.instance_id) <= set(part.loc[part.arm.eq("treatment"),
                                                                      "instance_id"].unique()):
                        gate = "missing_treatment_measurement"
                row = dict(key, effect_code="E4" if e4 else "E5", component_type=component,
                           treatment_sailings=nt, control_sailings=nc,
                           independent_sailings=part.sailing_key.nunique(),
                           treated_eligible_assignments=gt, control_eligible_assignments=gc,
                           measurement_rows=len(part), covered_rows=int(part.measurement_complete.sum()),
                           status=gate, observed=None, counterfactual=None, estimate=None,
                           lower=None, upper=None)
                row.update(scoped_support)
                if explicit_placebo and component == "placebo":
                    row.update(coverage)
                    if estimand_scope == FULL:
                        # The full denominator is a coverage diagnostic, not
                        # a duplicate estimate or a fleet-wide placebo claim.
                        if row["status"] == "supported":
                            row["status"] = "coverage_only"
                for arm in ("treatment", "control"):
                    side = part.loc[part.arm.eq(arm), "paid_receipts"]
                    row[f"{arm}_paid_receipts"] = (int(side.sum()) if len(side)
                        and side.notna().all() else None)
                if not e4:
                    instances = part[["instance_id", "capacity_adequate"]].drop_duplicates("instance_id")
                    row["capacity_status"], counts = capacity_summary(instances)
                    row.update(counts)
                    treatment = part.loc[part.arm.eq("treatment"), [
                        "discounted_sales", "off_rate_sales", "declared_discount_rate",
                    ]]
                    discount_known = (len(treatment) > 0 and treatment.discounted_sales.notna().all()
                                      and treatment.off_rate_sales.notna().all())
                    row["discounted_sales"] = (int(treatment.discounted_sales.sum())
                                               if discount_known else None)
                    row["off_rate_sales"] = (int(treatment.off_rate_sales.sum())
                                             if discount_known else None)
                    row["discount_status"] = ("verified_discounted_sales" if discount_known
                        and row["discounted_sales"] > 0 and row["off_rate_sales"] == 0
                        and all(Decimal(str(x)) == Decimal("0.20")
                                for x in treatment.declared_discount_rate.unique()) else "not_verified")
                    if component == "window" and gate == "supported":
                        if row["capacity_status"] != "adequate":
                            row["status"] = "capacity_not_demonstrated"
                        elif row["discount_status"] != "verified_discounted_sales":
                            row["status"] = "discount_not_demonstrated"
                base_row = row
                previous_component = component_key
            row = dict(base_row, outcome=outcome, estimand_scope=estimand_scope,
                       estimand="ratio" if as_ratio else "incremental_total",
                       denominator_basis="eligible_guest" if per_guest else "assignment_unit")
            if row["status"] == "supported" and support:
                result = _contrast(part, outcome, per_guest=per_guest, as_ratio=as_ratio)
                if result is None:
                    row["status"] = "insufficient_stratum_support"
                else:
                    row.update(result)
            rows.append(row)
    columns = ["scope_level", *SCOPE, "effect_code", "component_type", "outcome", "estimand",
               "denominator_basis", "treatment_sailings", "control_sailings",
               "independent_sailings", "treated_eligible_assignments", "control_eligible_assignments",
               "measurement_rows", "covered_rows", "treatment_paid_receipts", "control_paid_receipts",
               "capacity_status", "discount_status", "discounted_sales", "off_rate_sales",
               "status", "observed", "counterfactual", "estimate", "lower", "upper",
               "estimand_scope", *SUPPORT_FIELDS, *CAPACITY_FIELDS, *COVERAGE_FIELDS]
    return pd.DataFrame(rows, columns=columns)

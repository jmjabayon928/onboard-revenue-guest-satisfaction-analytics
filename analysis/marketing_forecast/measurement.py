"""Prespecified E4/E5 measurement contrasts; no generator truth inputs."""
from decimal import Decimal

import numpy as np
import pandas as pd

from analysis.marketing_forecast.promotion import (
    BOOTSTRAP_REPLICATES, INFERENCE_SEED, SCOPE, STRATA, _matched, _support, money,
)

MIN_RECEIPTS = 200


def _bounds(scores, center):
    """Bootstrap linearized whole-cluster scores (sailing plus repeated guest)."""
    frame = pd.DataFrame(scores, columns=["sailing", "guest", "score"])
    rng = np.random.default_rng(INFERENCE_SEED)
    draws = np.zeros(BOOTSTRAP_REPLICATES)
    for key in ("sailing", "guest"):
        values = frame.groupby(key).score.sum().to_numpy(float)
        if not len(values):
            continue
        values -= values.mean()
        for start in range(0, BOOTSTRAP_REPLICATES, 100):
            size = min(100, BOOTSTRAP_REPLICATES - start)
            draws[start:start + size] += rng.choice(
                values, (size, len(values)), replace=True
            ).sum(axis=1)
    return tuple(float(center + x) for x in np.quantile(draws, [0.025, 0.975]))


def _prepare(frame):
    # Match before inspecting measurement completeness; missing control evidence
    # is not allowed to disappear through the ordinary observation filter.
    frame = frame.assign(window_attribution_complete=True)
    return _matched(frame)


def _contrast(frame, outcome, *, per_guest=False, as_ratio=True):
    """Standardize controls to the treated denominator in each fixed stratum.

    Cluster linearization includes variation of both arms and of the guest
    denominator. Center within strata; sum shared cluster scores before draws.
    """
    totals = []
    for _, group in frame.groupby(STRATA, dropna=False):
        a = group[group.arm.eq("treatment")]
        b = group[group.arm.eq("control")]
        if a.empty:
            continue
        if len(b) < 2 or (b.assignment_unit.ne("guest").any()
                          and b.sailing_key.nunique() < 2):
            return None
        xa = a[outcome].map(lambda x: Decimal(str(x)))
        xb = b[outcome].map(lambda x: Decimal(str(x)))
        da = a.eligible_guests if per_guest else pd.Series(1, index=a.index)
        db = b.eligible_guests if per_guest else pd.Series(1, index=b.index)
        na, nb = int(da.sum()), int(db.sum())
        if min(na, nb) <= 0:
            return None
        ta, tb = sum(xa, Decimal(0)), sum(xb, Decimal(0))
        counter = tb * na / nb
        if outcome == "net_revenue" and not per_guest:
            counter = money(tb / nb) * na  # same cent rounding as certified fact
        totals.append((a, b, xa, xb, da, db, na, nb, ta, tb, counter))
    if not totals:
        return None
    observed = sum((x[8] for x in totals), Decimal(0))
    counter = sum((x[10] for x in totals), Decimal(0))
    if as_ratio and counter <= 0:
        return dict(observed=observed, counterfactual=counter, estimate=None,
                    lower=None, upper=None, status="zero_or_negative_counterfactual")
    estimate = observed / counter if as_ratio else observed - counter
    r = float(estimate) if as_ratio else 1.0
    scale = float(counter) if as_ratio else 1.0
    scores = []
    for a, b, xa, xb, da, db, na, nb, ta, tb, _ in totals:
        rate_b = float(tb / nb)
        # Treated denominator variation and control-rate estimation both enter.
        sa = xa.astype(float) - r * rate_b * da.astype(float)
        sb = -r * na / nb * (xb.astype(float) - rate_b * db.astype(float))
        # A common pooled contrast preserves between-stratum differences.
        sa = sa - (float(estimate) / sum(x[6] for x in totals) * da.astype(float)
                   if not as_ratio else 0)
        for g, residual in ((a, sa), (b, sb)):
            guests = g.guest_key if g.assignment_unit.eq("guest").all() else [None] * len(g)
            scores.extend(zip(g.sailing_key, guests, residual / scale, strict=True))
    low, high = _bounds(scores, float(estimate))
    return dict(observed=observed, counterfactual=counter, estimate=estimate,
                lower=low, upper=high, status="supported")


def _gate(frame, *, receipt_gate=False):
    if frame.empty or not frame.measurement_complete.eq(True).all():
        return "measurement_incomplete"
    if not frame.design_window_valid.eq(True).all():
        return "invalid_design_window"
    if not frame.assignment_method.eq("randomized").all() or not _support(frame)[0]:
        return "insufficient_independent_support"
    if receipt_gate:
        counts = frame.groupby("arm").paid_receipts.sum()
        if min(counts.get("treatment", 0), counts.get("control", 0)) < MIN_RECEIPTS:
            return "insufficient_paid_receipts"
        baseline = _contrast(frame, "paid_receipts")
        if baseline is None or baseline["counterfactual"] < MIN_RECEIPTS:
            return "insufficient_matched_baseline_receipts"
    return "supported"


def evaluate_measurements(measurements, inventory):
    """Separate ship and fleet outputs. Missing treatment inventory blocks scope."""
    if measurements.duplicated(["instance_id", "evaluation_unit_id", "component_id"]).any():
        raise ValueError("Duplicate promotion measurement unit")
    rows = []
    scopes = [(SCOPE, k, g, "ship") for k, g in measurements.groupby(SCOPE, dropna=False)]
    scopes += [(SCOPE[1:], k, g, "fleet")
               for k, g in measurements.groupby(SCOPE[1:], dropna=False)]
    for cols, keys, group, level in scopes:
        key = dict(zip(cols, keys, strict=True))
        key.update(scope_level=level, ship_key=key.get("ship_key"))
        inv = inventory
        for col in cols:
            inv = inv[inv[col].eq(key[col])]
        required = inv[~inv.comparison_status.eq("control_only")]
        valid_inventory = (not required.empty and required.comparison_supported.all()
                           and set(required.instance_id) <= set(group.instance_id))
        e4 = group.effect_code.eq("E4").all()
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
        for component, outcome, per_guest, as_ratio in specs:
            part = group[group.component_type.isin(["window", "adjacent"])] if (
                component == "two_window") else group[group.component_type.eq(component)]
            part = _prepare(part)
            support, nt, nc, gt, gc = _support(part)
            gate = "supported" if valid_inventory else "warehouse_scope_unsupported"
            if gate == "supported":
                if component == "two_window":
                    for c in ("window", "adjacent"):
                        gate = _gate(part[part.component_type.eq(c)], receipt_gate=True)
                        if gate != "supported":
                            break
                else:
                    gate = _gate(part, receipt_gate=e4 and component != "placebo")
            if gate == "supported":
                if not set(required.instance_id) <= set(part.loc[part.arm.eq("treatment"),
                                                                  "instance_id"]):
                    gate = "missing_treatment_measurement"
            row = dict(key, effect_code="E4" if e4 else "E5", component_type=component,
                       outcome=outcome, estimand="ratio" if as_ratio else "incremental_total",
                       denominator_basis="eligible_guest" if per_guest else "assignment_unit",
                       treatment_sailings=nt, control_sailings=nc,
                       independent_sailings=part.sailing_key.nunique(),
                       treated_eligible_assignments=gt, control_eligible_assignments=gc,
                       measurement_rows=len(part), covered_rows=int(part.measurement_complete.sum()),
                       status=gate, observed=None, counterfactual=None, estimate=None,
                       lower=None, upper=None)
            for arm in ("treatment", "control"):
                side = part[part.arm.eq(arm)]
                row[f"{arm}_paid_receipts"] = (int(side.paid_receipts.sum()) if len(side)
                    and side.paid_receipts.notna().all() else None)
            if not e4:
                instances = part.drop_duplicates("instance_id")
                capacity_known = (len(instances) > 0 and instances.capacity_adequate.notna().all())
                row["capacity_status"] = ("adequate" if instances.capacity_adequate.eq(True).all()
                    else "constrained") if capacity_known else "missing"
                treatment = part[part.arm.eq("treatment")]
                discount_known = (len(treatment) > 0 and treatment.discounted_sales.notna().all()
                                  and treatment.off_rate_sales.notna().all())
                row["discounted_sales"] = (int(treatment.discounted_sales.sum())
                                           if discount_known else None)
                row["off_rate_sales"] = (int(treatment.off_rate_sales.sum())
                                         if discount_known else None)
                row["discount_status"] = ("verified_discounted_sales" if discount_known
                    and row["discounted_sales"] > 0 and row["off_rate_sales"] == 0
                    and treatment.declared_discount_rate.map(lambda x: Decimal(str(x)))
                    .eq(Decimal("0.20")).all() else "not_verified")
                if component == "window" and gate == "supported":
                    if row["capacity_status"] != "adequate":
                        row["status"] = "capacity_not_demonstrated"
                    elif row["discount_status"] != "verified_discounted_sales":
                        row["status"] = "discount_not_demonstrated"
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
               "status", "observed", "counterfactual", "estimate", "lower", "upper"]
    return pd.DataFrame(rows, columns=columns)

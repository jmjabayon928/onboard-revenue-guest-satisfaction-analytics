"""Assignment-based campaign and promotion measures from the certified marts."""
from decimal import Decimal, ROUND_HALF_UP

import numpy as np
import pandas as pd
from scipy.stats import t

CENT = Decimal("0.01")
MIN_CLUSTERS = 8
SCOPE = ["ship_key", "promotion_key", "campaign_key"]
STRATA = [
    "ship_key", "promotion_key", "campaign_key", "itinerary_id", "season_group",
    "day_type", "weekday", "local_start_hour", "assignment_unit", "component_id",
    "instance_scope",
]
COMPONENTS = ("window", "adjacent", "affected_venue")
MONEY = ("observed_net_revenue", "counterfactual_net_revenue", "observed_margin",
         "counterfactual_margin", "execution_cost")


def money(value):
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


def ratio(numerator, denominator):
    return numerator / denominator if denominator > 0 else None


def campaign_funnel(exposure):
    """One eligible assigned guest-instance is one opportunity, not one unique fleet guest."""
    rows = []
    for keys, group in exposure.groupby(SCOPE + ["campaign_channel", "arm"], dropna=False):
        row = dict(zip(SCOPE + ["campaign_channel", "arm"], keys, strict=True))
        if group.duplicated(["instance_id", "guest_key", "sailing_key"]).any():
            raise ValueError("Duplicate campaign opportunity")
        n = len(group)
        row.update(eligible_assigned=n, unique_guests=group.guest_key.nunique(),
                   assignment_units=group.assignment_unit_id.nunique())
        for flag in ("exposed", "engaged", "redeemed", "converted"):
            row[flag] = int(group[flag].sum())
            row[f"{flag}_rate"] = ratio(row[flag], n)
        row["conversion_among_reached"] = ratio(
            int((group.exposed & group.converted).sum()), row["exposed"]
        )
        row["status"] = "descriptive"
        rows.append(row)
    return pd.DataFrame(rows)


def _scores(observations, outcome):
    """Influence scores for a stratified total contrast, reusing shared controls once.

    Cluster across sailings for ship-level estimates, including venue-time and guest
    assignments. A cluster can contribute to both arms; do not treat arms as independent
    when computing the variance. Singleton strata cannot identify within-arm variance.
    """
    o = observations.copy()
    o["instance_scope"] = o.instance_id.where(o.assignment_unit.eq("guest"), "")
    scores = []
    diagnostics = []
    for _, group in o.groupby(STRATA, dropna=False):
        treated = group[group.arm.eq("treatment")]
        control = group[group.arm.eq("control")]
        if treated.empty:
            continue
        if (len(control) < 2 or len(treated) < 2
                or not group.assignment_method.eq("randomized").all()
                or not group.window_attribution_complete.all()):
            return None, "insufficient_stratum_support", diagnostics
        nt, nc = len(treated), len(control)
        a = treated[outcome].astype(float)
        b = control[outcome].astype(float)
        for frame, residual in ((treated, a - a.mean()),
                                (control, -(nt / nc) * (b - b.mean()))):
            scores.extend(zip(frame.sailing_key, residual, strict=True))
        x = treated.eligible_guests.astype(float)
        y = control.eligible_guests.astype(float)
        scale = np.sqrt((x.var(ddof=1) + y.var(ddof=1)) / 2)
        difference = x.mean() - y.mean()
        smd = difference / scale if scale > 0 else (0.0 if difference == 0 else np.inf)
        diagnostics.append((nt, nc, float(smd)))
    return scores, "supported", diagnostics


def _interval(scores, center, clusters):
    if scores is None or clusters < MIN_CLUSTERS:
        return None, None
    grouped = pd.DataFrame(scores, columns=["cluster", "score"]).groupby("cluster").score.sum()
    # The cluster score covariance includes shared controls and all disjoint components.
    variance = clusters / (clusters - 1) * float((grouped ** 2).sum())
    width = t.ppf(0.975, clusters - 1) * np.sqrt(variance)
    return money(float(center) - width), money(float(center) + width)


def evaluate_promotions(observations, components, status):
    """Ship/promotion/campaign totals; never aggregate away unsupported treatment scopes."""
    result, diagnostics = [], []
    for keys, inventory in status.groupby(SCOPE, dropna=False):
        key = dict(zip(SCOPE, keys, strict=True))
        ids = set(inventory.instance_id)
        obs = observations[observations.instance_id.isin(ids)]
        fact = components[components.instance_id.isin(ids)]
        required = inventory[~inventory.comparison_status.eq("control_only")]
        nt = obs.loc[obs.arm.eq("treatment"), "sailing_key"].nunique()
        nc = obs.loc[obs.arm.eq("control"), "sailing_key"].nunique()
        clusters = obs.sailing_key.nunique()
        posted = sum(map(money, inventory.posted_execution_cost), Decimal(0))
        reason = "supported"
        if required.empty:
            reason = "control_only"
        elif not required.comparison_supported.all():
            reason = "warehouse_scope_unsupported"
        elif set(required.instance_id) != set(fact.instance_id):
            raise ValueError("Missing certified treatment components")
        elif sum(map(money, fact.execution_cost), Decimal(0)) != posted:
            raise ValueError("Execution cost does not reconcile")
        elif min(nt, nc) < MIN_CLUSTERS:
            reason = "insufficient_independent_sailings"

        for component in (*COMPONENTS, "full_scope"):
            subset = fact if component == "full_scope" else fact[fact.component_type.eq(component)]
            observed = obs if component == "full_scope" else obs[obs.component_type.eq(component)]
            row = dict(key, component_type=component, treatment_sailings=nt,
                       control_sailings=nc, independent_clusters=clusters,
                       treatment_units=len(subset), instance_count=len(required),
                       status=reason, posted_scope_cost=posted)
            if reason == "supported" and subset.empty:
                row["status"] = "not_applicable"
            if row["status"] == "supported":
                revenue_scores, r_status, balance = _scores(observed, "observed_net_revenue")
                margin_scores, m_status, _ = _scores(observed, "observed_margin")
                row["max_abs_eligible_size_smd"] = max(
                    (abs(x[2]) for x in balance), default=None
                )
                if r_status != "supported" or m_status != "supported":
                    row["status"] = "insufficient_stratum_support"
                else:
                    totals = {
                        col: sum(map(money, subset[col]), Decimal(0)) for col in MONEY
                    }
                    revenue = totals["observed_net_revenue"] - totals["counterfactual_net_revenue"]
                    margin = (
                        totals["observed_margin"] - totals["counterfactual_margin"]
                        - totals["execution_cost"]
                    )
                    active_clusters = observed.sailing_key.nunique()
                    row.update(totals, incremental_revenue=revenue, incremental_margin=margin,
                               roi=ratio(margin, totals["execution_cost"]),
                               independent_clusters=active_clusters)
                    row["revenue_lower"], row["revenue_upper"] = _interval(
                        revenue_scores, revenue, active_clusters
                    )
                    row["margin_lower"], row["margin_upper"] = _interval(
                        margin_scores, margin, active_clusters
                    )
                    row["roi_lower"] = (
                        ratio(row["margin_lower"], totals["execution_cost"])
                        if row["margin_lower"] is not None else None
                    )
                    row["roi_upper"] = (
                        ratio(row["margin_upper"], totals["execution_cost"])
                        if row["margin_upper"] is not None else None
                    )
            diagnostics.append(dict(key, component_type=component,
                                    status=row["status"], treatment_sailings=nt,
                                    control_sailings=nc, minimum_sailings_per_arm=MIN_CLUSTERS,
                                    max_abs_eligible_size_smd=row.get(
                                        "max_abs_eligible_size_smd"
                                    )))
            result.append(row)
    return pd.DataFrame(result), pd.DataFrame(diagnostics)

"""Assignment-based campaign and promotion measures from the certified marts."""
from decimal import Decimal, ROUND_HALF_UP
from itertools import chain

import numpy as np
import pandas as pd

from analysis.marketing_forecast.coverage import SUPPORT_FIELDS, support_summary
from analysis.marketing_forecast.performance import (
    bootstrap_draws, match, promotion_scores, scope_groups,
)

CENT = Decimal("0.01")
MIN_CLUSTERS = 24
MIN_GUEST_ASSIGNMENTS = 400
MIN_GUEST_SAILINGS = 12
BOOTSTRAP_REPLICATES = 2000
INFERENCE_SEED = 7301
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
                   assignment_units=len(group[["instance_id", "assignment_unit_id"]].drop_duplicates()),
                   independent_sailings=group.sailing_key.nunique(),
                   unique_reached_guests=group.loc[group.exposed.astype(bool), "guest_key"].nunique())
        for flag in ("exposed", "engaged", "redeemed", "converted"):
            row[flag] = int(group[flag].sum())
            row[f"{flag}_rate"] = ratio(row[flag], n)
        row["conversion_among_reached"] = ratio(
            int((group.exposed & group.converted).sum()), row["exposed"]
        )
        row["status"] = "descriptive"
        rows.append(row)
    return pd.DataFrame(rows, columns=SCOPE + ["campaign_channel", "arm",
        "eligible_assigned", "unique_guests", "assignment_units", "independent_sailings",
        "unique_reached_guests", "exposed", "exposed_rate",
        "engaged", "engaged_rate", "redeemed", "redeemed_rate", "converted", "converted_rate",
        "conversion_among_reached", "status"])


def _matched(observations):
    """Exclude only noncontributing controls, never an unsupported treated stratum."""
    return match(observations, STRATA)


def _scores(observations, outcome, *, matched=False):
    frame = observations if matched else _matched(observations)
    return promotion_scores(frame, STRATA, outcome)


def _interval(scores, center):
    if scores is None:
        return None, None
    draws = bootstrap_draws(scores, replicates=BOOTSTRAP_REPLICATES,
                            seed=INFERENCE_SEED, minimum=MIN_GUEST_SAILINGS)
    if draws is None:
        return None, None
    low, high = np.quantile(draws, [0.025, 0.975])
    return money(float(center) + low), money(float(center) + high)


def _support_matched(observations):
    columns = ["instance_id", "evaluation_unit_id", "arm", "sailing_key",
               "eligible_guests", "assignment_unit"]
    if "guest_key" in observations:
        columns.append("guest_key")
    units = observations[columns].drop_duplicates(["instance_id", "evaluation_unit_id"])
    treated = units[units.arm.eq("treatment")]
    control = units[units.arm.eq("control")]
    nt, nc = treated.sailing_key.nunique(), control.sailing_key.nunique()
    gt, gc = int(treated.eligible_guests.sum()), int(control.eligible_guests.sum())
    assignment = units.assignment_unit.unique().tolist()
    if assignment == ["guest"]:
        unique_guests = (min(treated.guest_key.nunique(), control.guest_key.nunique())
                         if "guest_key" in units and units.guest_key.notna().all() else 0)
        supported = (unique_guests >= MIN_GUEST_ASSIGNMENTS
                     and min(nt, nc) >= MIN_GUEST_SAILINGS)
    elif assignment and set(assignment) <= {"sailing", "venue_time"}:
        supported = min(nt, nc) >= MIN_CLUSTERS
    else:
        supported = False
    return supported, nt, nc, gt, gc


def _support(observations):
    return _support_matched(_matched(observations))


def _select_instances(frame, ids):
    mask = frame.instance_id.isin(ids)
    return frame if mask.all() else frame.loc[mask]


def evaluate_promotions(observations, components, status):
    """Ship/promotion/campaign totals; never aggregate away unsupported treatment scopes."""
    result, diagnostics = [], []
    # Strata include ship/promotion/campaign, so matching is scope-local even
    # when performed once before separate ship and fleet calculations.
    if not status.empty:
        observations = _matched(_select_instances(observations, status.instance_id.unique()))
    scopes = chain(
        ((SCOPE, keys, inventory, "ship") for keys, inventory in scope_groups(status, SCOPE)),
        ((SCOPE[1:], keys, inventory, "fleet") for keys, inventory in scope_groups(status, SCOPE[1:])),
    )
    for columns, keys, inventory, level in scopes:
        key = dict(zip(columns, keys, strict=True))
        key.update(scope_level=level, ship_key=key.get("ship_key"))
        ids = set(inventory.instance_id)
        obs = _select_instances(observations, ids)
        fact = _select_instances(components, ids)
        required = inventory[~inventory.comparison_status.eq("control_only")]
        supported = _support_matched(obs)[0]
        scoped_support = support_summary(inventory)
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
        elif not supported:
            reason = "insufficient_independent_sailings"

        for component in (*COMPONENTS, "full_scope"):
            subset = fact if component == "full_scope" else fact[fact.component_type.eq(component)]
            observed = obs if component == "full_scope" else obs[obs.component_type.eq(component)]
            matched = observed
            active_support, nt, nc, gt, gc = _support_matched(matched)
            clusters = matched.sailing_key.nunique()
            treatment_units = (int(subset.treatment_unit_count.sum())
                               if "treatment_unit_count" in subset else len(subset))
            row = dict(key, component_type=component, treatment_sailings=nt,
                       control_sailings=nc, independent_clusters=clusters,
                       treatment_units=treatment_units, instance_count=len(required),
                       treated_eligible_assignments=gt, control_eligible_assignments=gc,
                       status=reason, posted_scope_cost=posted)
            row.update(scoped_support)
            row.update(dict.fromkeys((*MONEY, "incremental_revenue", "incremental_margin",
                                      "roi", "revenue_lower", "revenue_upper", "margin_lower",
                                      "margin_upper", "roi_lower", "roi_upper",
                                      "revenue_uplift_rate")))
            if reason == "supported" and subset.empty:
                row["status"] = "not_applicable"
            if row["status"] == "supported" and not active_support:
                row["status"] = "insufficient_component_support"
            if row["status"] == "supported" and component == "full_scope":
                for _, component_rows in matched.groupby("component_id", observed=True):
                    if not _support_matched(component_rows)[0]:
                        row["status"] = "insufficient_component_support"
                        break
            if row["status"] == "supported":
                revenue_scores, r_status, balance = _scores(observed, "observed_net_revenue", matched=True)
                margin_scores, m_status, _ = _scores(observed, "observed_margin", matched=True)
                row["max_abs_eligible_size_smd"] = max(
                    (abs(x[2]) for x in balance if x[2] is not None), default=None
                )
                row["undefined_balance_strata"] = sum(x[2] is None for x in balance)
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
                    active_clusters = matched.sailing_key.nunique()
                    row.update(totals, incremental_revenue=revenue, incremental_margin=margin,
                               roi=ratio(margin, totals["execution_cost"]),
                               revenue_uplift_rate=ratio(
                                   revenue, totals["counterfactual_net_revenue"]
                               ),
                               independent_clusters=active_clusters)
                    row["revenue_lower"], row["revenue_upper"] = _interval(
                        revenue_scores, revenue
                    )
                    row["margin_lower"], row["margin_upper"] = _interval(
                        margin_scores, margin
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
                                    control_sailings=nc, minimum_cluster_sailings_per_arm=MIN_CLUSTERS,
                                    minimum_guest_assignments_per_arm=MIN_GUEST_ASSIGNMENTS,
                                    minimum_guest_sailings_per_arm=MIN_GUEST_SAILINGS,
                                    undefined_balance_strata=row.get("undefined_balance_strata"),
                                    max_abs_eligible_size_smd=row.get(
                                        "max_abs_eligible_size_smd"
                                    )))
            diagnostics[-1].update(scoped_support)
            result.append(row)
    columns = ["scope_level", *SCOPE, "component_type", "status", "treatment_sailings",
               "control_sailings", "independent_clusters", "treatment_units", "instance_count",
               "treated_eligible_assignments", "control_eligible_assignments", "posted_scope_cost",
               *MONEY, "incremental_revenue", "incremental_margin", "roi", "revenue_uplift_rate",
               "revenue_lower", "revenue_upper", "margin_lower", "margin_upper", "roi_lower",
               "roi_upper", "max_abs_eligible_size_smd", "undefined_balance_strata", *SUPPORT_FIELDS]
    diagnostic_columns = ["scope_level", *SCOPE, "component_type", "status", "treatment_sailings",
                          "control_sailings", "minimum_cluster_sailings_per_arm",
                          "minimum_guest_assignments_per_arm", "minimum_guest_sailings_per_arm",
                          "undefined_balance_strata", "max_abs_eligible_size_smd", *SUPPORT_FIELDS]
    return pd.DataFrame(result, columns=columns), pd.DataFrame(diagnostics, columns=diagnostic_columns)


def placebo_diagnostics(observations, placebo):
    """Negative-control contrast only when every contributing unit has coverage."""
    window = observations[observations.component_type.eq("window")].copy()
    window = window.merge(placebo, on=["instance_id", "evaluation_unit_id"],
                          how="left", validate="one_to_one")
    rows = []
    for keys, group in window.groupby(SCOPE, dropna=False):
        key = dict(zip(SCOPE, keys, strict=True))
        group = _matched(group)
        covered = group.prior_eligible_guests.eq(group.eligible_guests)
        support, nt, nc, gt, gc = _support(group)
        row = dict(key, status="prior_period_unavailable", units=len(group),
                   covered_units=int(covered.sum()), treatment_sailings=nt,
                   control_sailings=nc, treated_eligible_assignments=gt,
                   control_eligible_assignments=gc, estimate=None, lower=None, upper=None)
        if covered.all() and support:
            scored, reason, _ = _scores(group, "prior_revenue")
            if reason == "supported":
                total = Decimal(0)
                for _, stratum in group.groupby(STRATA, dropna=False, observed=True):
                    a = stratum[stratum.arm.eq("treatment")].prior_revenue
                    b = stratum[stratum.arm.eq("control")].prior_revenue
                    if len(a):
                        total += sum(map(money, a), Decimal(0)) - len(a) * money(
                            sum(map(money, b), Decimal(0)) / len(b)
                        )
                low, high = _interval(scored, total)
                row.update(estimate=total, lower=low, upper=high,
                           status=("placebo_nonzero" if low is not None and
                                   (low > 0 or high < 0) else "placebo_inconclusive"))
        rows.append(row)
    return pd.DataFrame(rows, columns=SCOPE + [
        "status", "units", "covered_units", "treatment_sailings", "control_sailings",
        "treated_eligible_assignments", "control_eligible_assignments",
        "estimate", "lower", "upper",
    ])

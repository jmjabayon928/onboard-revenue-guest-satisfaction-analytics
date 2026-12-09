"""Assignment-based campaign and promotion measures from the certified marts."""
from decimal import Decimal, ROUND_HALF_UP

import numpy as np
import pandas as pd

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
    o = observations.copy()
    o["instance_scope"] = o.instance_id.where(o.assignment_unit.eq("guest"), "")
    treated = o[o.arm.eq("treatment")]
    control = o[o.arm.eq("control") & o.assignment_method.eq("randomized")
                & o.window_attribution_complete.eq(True)]
    relevant = treated[STRATA].drop_duplicates()
    return pd.concat([treated, control.merge(relevant, on=STRATA, how="inner")],
                     ignore_index=True)


def _scores(observations, outcome):
    """Weighted fixed-stratum contrast, with sailing-level influence scores.

    Each stratum is weighted by its treated unit count. Center residuals using
    the pooled component-specific treatment contrast, not a saturated treatment
    effect per stratum: singleton treated strata otherwise have zero residual.
    """
    o = _matched(observations)
    strata, diagnostics = [], []
    for _, group in o.groupby(STRATA, dropna=False):
        treated = group[group.arm.eq("treatment")]
        control = group[group.arm.eq("control")]
        if treated.empty:
            continue
        if (len(control) < 2 or not group.assignment_method.eq("randomized").all()
                or not group.window_attribution_complete.all()):
            return None, "insufficient_stratum_support", diagnostics
        nt, nc = len(treated), len(control)
        a, b = treated[outcome].astype(float), control[outcome].astype(float)
        difference = a.mean() - b.mean()
        strata.append((treated, control, a, b, difference))
        x, y = treated.eligible_guests.astype(float), control.eligible_guests.astype(float)
        scale = np.sqrt((x.var(ddof=0) + y.var(ddof=0)) / 2)
        gap = x.mean() - y.mean()
        smd = gap / scale if scale > 0 else (0.0 if gap == 0 else None)
        diagnostics.append((nt, nc, smd))
    if not strata:
        return None, "insufficient_stratum_support", diagnostics
    pooled = {}
    for treated, _, _, _, difference in strata:
        component = treated.component_id.iloc[0]
        total, count = pooled.get(component, (0, 0))
        pooled[component] = (total + len(treated) * difference, count + len(treated))
    scores = []
    for treated, control, a, b, difference in strata:
        total, count = pooled[treated.component_id.iloc[0]]
        offset = (difference - total / count) / 2
        for frame, residual in ((treated, a - a.mean() + offset),
                                (control, -(len(treated) / len(control)) *
                                 (b - b.mean() - offset))):
            guests = (frame.guest_key if frame.assignment_unit.eq("guest").all()
                      and "guest_key" in frame else [None] * len(frame))
            scores.extend(zip(frame.sailing_key, guests, residual, strict=True))
    return scores, "supported", diagnostics


def _interval(scores, center):
    """Cluster-score bootstrap; shared controls/components travel together."""
    if not scores:
        return None, None
    frame = pd.DataFrame(scores, columns=["sailing", "guest", "score"])
    rng = np.random.default_rng(INFERENCE_SEED)
    draws = np.zeros(BOOTSTRAP_REPLICATES)
    # Resample whole cluster scores. For guest randomization, add the separate
    # guest-cluster distribution to retain repeat-guest dependence across
    # sailings. This deliberately does not subtract intersection variance;
    # it is a conservative two-way approximation, not an exact design CI.
    for cluster in ("sailing", "guest"):
        values = frame.groupby(cluster).score.sum().to_numpy(float)
        n = len(values)
        if cluster == "guest" and n == 0:
            continue
        if n < MIN_GUEST_SAILINGS:
            return None, None
        values -= values.mean()
        for offset in range(0, BOOTSTRAP_REPLICATES, 100):
            size = min(100, BOOTSTRAP_REPLICATES - offset)
            draws[offset:offset + size] += rng.choice(
                values, (size, n), replace=True
            ).sum(axis=1)
    low, high = np.quantile(draws, [0.025, 0.975])
    return money(float(center) + low), money(float(center) + high)


def _support(observations):
    units = _matched(observations).drop_duplicates(["instance_id", "evaluation_unit_id"])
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


def evaluate_promotions(observations, components, status):
    """Ship/promotion/campaign totals; never aggregate away unsupported treatment scopes."""
    result, diagnostics = [], []
    scopes = [(SCOPE, keys, inventory, "ship") for keys, inventory in
              status.groupby(SCOPE, dropna=False)]
    scopes.extend((SCOPE[1:], keys, inventory, "fleet") for keys, inventory in
                  status.groupby(SCOPE[1:], dropna=False))
    for columns, keys, inventory, level in scopes:
        key = dict(zip(columns, keys, strict=True))
        key.update(scope_level=level, ship_key=key.get("ship_key"))
        ids = set(inventory.instance_id)
        obs = observations[observations.instance_id.isin(ids)]
        fact = components[components.instance_id.isin(ids)]
        required = inventory[~inventory.comparison_status.eq("control_only")]
        supported, nt, nc, gt, gc = _support(obs)
        clusters = _matched(obs).sailing_key.nunique()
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
            matched = _matched(observed)
            active_support, nt, nc, gt, gc = _support(matched)
            clusters = matched.sailing_key.nunique()
            row = dict(key, component_type=component, treatment_sailings=nt,
                       control_sailings=nc, independent_clusters=clusters,
                       treatment_units=len(subset), instance_count=len(required),
                       treated_eligible_assignments=gt, control_eligible_assignments=gc,
                       status=reason, posted_scope_cost=posted)
            row.update(dict.fromkeys((*MONEY, "incremental_revenue", "incremental_margin",
                                      "roi", "revenue_lower", "revenue_upper", "margin_lower",
                                      "margin_upper", "roi_lower", "roi_upper",
                                      "revenue_uplift_rate")))
            if reason == "supported" and subset.empty:
                row["status"] = "not_applicable"
            if row["status"] == "supported" and not active_support:
                row["status"] = "insufficient_component_support"
            if row["status"] == "supported" and component == "full_scope":
                for _, component_rows in matched.groupby("component_id"):
                    if not _support(component_rows)[0]:
                        row["status"] = "insufficient_component_support"
                        break
            if row["status"] == "supported":
                revenue_scores, r_status, balance = _scores(observed, "observed_net_revenue")
                margin_scores, m_status, _ = _scores(observed, "observed_margin")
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
            result.append(row)
    columns = ["scope_level", *SCOPE, "component_type", "status", "treatment_sailings",
               "control_sailings", "independent_clusters", "treatment_units", "instance_count",
               "treated_eligible_assignments", "control_eligible_assignments", "posted_scope_cost",
               *MONEY, "incremental_revenue", "incremental_margin", "roi", "revenue_uplift_rate",
               "revenue_lower", "revenue_upper", "margin_lower", "margin_upper", "roi_lower",
               "roi_upper", "max_abs_eligible_size_smd", "undefined_balance_strata"]
    diagnostic_columns = ["scope_level", *SCOPE, "component_type", "status", "treatment_sailings",
                          "control_sailings", "minimum_cluster_sailings_per_arm",
                          "minimum_guest_assignments_per_arm", "minimum_guest_sailings_per_arm",
                          "undefined_balance_strata", "max_abs_eligible_size_smd"]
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
                group["instance_scope"] = group.instance_id.where(
                    group.assignment_unit.eq("guest"), ""
                )
                total = Decimal(0)
                for _, stratum in group.groupby(STRATA, dropna=False):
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

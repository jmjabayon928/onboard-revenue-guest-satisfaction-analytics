"""Horizon dining: measured operational mechanisms and comparative diagnostics."""

import pandas as pd

from analysis.revenue_guest.reporting import groups, total
from analysis.revenue_guest.statistics import dining_did, grouped_difference, metric, ratio

ONSET = "2025-07-01"
PLACEBO = "2024-07-01"
DINING = "Specialty Dining"


def _period(frame):
    return frame.assign(month=frame.date_key.str[:7],
                        period=frame.date_key.map(
                            lambda value: "post" if value >= ONSET else "pre"))


def operations_summary(operations):
    """All observed venues, with monthly comparisons and explicit event denominators."""
    data = _period(operations)
    rows = []
    scopes = (
        ("ship_key", "revenue_center_key", "month"),
        ("ship_key", "venue_key", "month"),
        ("ship_key", "revenue_center_key", "period"),
    )
    for scope in scopes:
        for keys, block in groups(data, scope):
            available, planned = total(block.available_capacity), total(block.planned_capacity)
            requested, fulfilled, lost = (total(block[col]) for col in
                                          ("requested", "fulfilled", "lost"))
            wait, waits = total(block.wait_sum), total(block.wait_observations)
            hours = total(block.capacity_positive_hours)
            unknown = total(block.unknown_capacity_events)
            events = int(block.operation_events.sum())
            common = dict(**keys, sample_size=events, grain=" × ".join(scope),
                          scope="observed venue operation intervals",
                          limitation="Not complete venue-day coverage; hours are summed observed "
                                     "capacity-positive intervals, not certified open hours.")
            for name, unit, n, d, point in [
                ("available_capacity", "slots", available, None, available),
                ("planned_capacity", "slots", planned, None, planned),
                ("available_to_planned_capacity", "fraction", available, planned,
                 ratio(available, planned) if unknown == 0 else None),
                ("reservations_requested", "reservations", requested, None, requested),
                ("reservations_fulfilled", "reservations", fulfilled, None, fulfilled),
                ("lost_reservations", "reservations", lost, None, lost),
                ("reservation_fulfilment_rate", "fraction", fulfilled, requested,
                 ratio(fulfilled, requested)),
                ("lost_reservation_rate", "fraction", lost, requested, ratio(lost, requested)),
                ("mean_wait_minutes", "minutes", wait, waits, ratio(wait, waits)),
                ("observed_capacity_positive_hours", "hours", hours, None, hours),
                ("unknown_capacity_events", "events", unknown, None, unknown),
            ]:
                rows.append(metric(name, unit, n, d, estimate=point, **common))
    return pd.DataFrame(rows)


def dining_budget(base):
    """Budget is center-grained; no allocation to individual venues or survey responders."""
    data = base[base.revenue_center == DINING].copy()
    data["period"] = data.month.map(lambda value: "post" if value >= ONSET[:7] else "pre")
    rows = []
    for scope in (("ship_key", "period"), ("ship_key", "month")):
        for keys, block in groups(data, scope):
            actual, amount = total(block.net_revenue), total(block.allocated_amount)
            expected, covered, invalid = (int(block[key].sum()) for key in
                                          ("expected_days", "covered_days", "invalid_days"))
            if not expected or expected != covered or invalid:
                amount = None
            rows.append(metric("revenue_vs_budget_pct", "fraction", actual, amount,
                               estimate=ratio(actual, amount, change=True), **keys,
                               sample_size=expected, covered_days=covered, invalid_days=invalid,
                               revenue_center_key=block.revenue_center_key.iloc[0],
                               revenue_center=DINING, budget_version="approved-v1",
                               grain=" × ".join(scope) + " × revenue center",
                               scope="Specialty Dining center, independently allocated plan",
                               limitation="Missing/mixed version or no planned days is unsupported."))
    return pd.DataFrame(rows)


def dining_revenue(days):
    data = _period(days)
    rows = []
    for scope in (("ship_key", "month"), ("ship_key", "period")):
        for keys, block in groups(data, scope):
            amount, pcd = total(block.dining_net_revenue), total(block.pcd)
            rows.append(metric("dining_net_revenue", "USD", amount, estimate=amount,
                               sample_size=len(block), **keys, grain=" × ".join(scope),
                               scope="Specialty Dining service revenue"))
            rows.append(metric("dining_revenue_per_pcd", "USD/guest-day", amount, pcd,
                               estimate=ratio(amount, pcd), sample_size=len(block), **keys,
                               grain=" × ".join(scope),
                               scope="Specialty Dining, whole eligible ship PCD"))
    return pd.DataFrame(rows)


def dining_ratings(ratings):
    data = _period(ratings[ratings.revenue_center == DINING].copy())
    data["csat"] = pd.to_numeric(data.csat)
    data = data[data.csat.between(1, 5)]
    rows = []
    for scope in (("ship_key", "month"), ("ship_key", "period"),
                  ("ship_key", "venue_key", "month")):
        for keys, block in groups(data, scope):
            n, count = int(block.csat.sum()), len(block)
            top = int((block.csat >= 4).sum())
            for name, unit, numerator, point in (
                ("dining_venue_csat_avg", "points", n, ratio(n, count)),
                ("dining_venue_csat_top2_pct", "fraction", top, ratio(top, count)),
            ):
                rows.append(metric(name, unit, numerator, count, estimate=point,
                                   sample_size=count, **keys, grain=" × ".join(scope),
                                   scope="valid Specialty Dining venue ratings, rated service date",
                                   limitation="Responding venue ratings, not all diners."))
    if not rows:
        rows.append(metric("dining_venue_csat_avg", "points", sample_size=0,
                           ship_key=None, month=None, period=None, venue_key=None,
                           grain="ship_key × month",
                           scope="valid Specialty Dining ratings",
                           limitation="No valid Specialty Dining ratings."))
    return pd.DataFrame(rows)


def _comparative_rows(frame, outcome, weight, name, unit, *, minimum=1):
    rows = []
    specs = (
        ("did", frame, ONSET, False),
        ("pretrend", frame, ONSET, True),
        ("placebo", frame[frame.date_key < ONSET], PLACEBO, False),
    )
    for kind, data, onset, pretrend in specs:
        result = dining_did(data, outcome=outcome, weight=weight,
                            minimum_per_cell=minimum, onset=onset, pretrend=pretrend)
        rows.append(metric(f"{name}_{kind}", unit + ("/month" if pretrend else ""),
                           **result, grain="sailing × rated/service day",
                           method="Weighted comparative regression, sailing-cluster 95% CI",
                           scope="Dawn versus Horizon, shared itineraries, season and day type",
                           comparison=kind, onset=onset,
                           limitation="Observational comparative change; minimum 12 sailings "
                                      "per ship-period, common support. Placebo and pretrend "
                                      "diagnostics are not proof of parallel trends."))
    return rows


def dining_comparison(days, operations, ratings):
    """Predeclared onset, untreated ship, shared itinerary support and diagnostic contrasts."""
    rows = []
    dimensions = ["ship_id", "sailing_key", "itinerary_key", "date_key", "day_type"]
    day = days[days.pcd > 0].copy()
    day["dining_yield"] = day.dining_net_revenue.astype(float) / day.pcd.astype(float)
    rows.extend(_comparative_rows(day, "dining_yield", "pcd", "dining_revenue_yield", "USD/guest-day"))
    ops = operations[operations.revenue_center == DINING].copy()
    value_cols = ["available_capacity", "planned_capacity", "requested", "fulfilled",
                  "lost", "wait_sum", "wait_observations", "unknown_capacity_events"]
    for column in value_cols:
        ops[column] = pd.to_numeric(ops[column], errors="coerce")
    daily = ops.groupby(dimensions, as_index=False)[value_cols].sum(min_count=1)
    for name, n, d, unit in (
        ("capacity", "available_capacity", "planned_capacity", "fraction"),
        ("fulfilment", "fulfilled", "requested", "fraction"),
        ("lost", "lost", "requested", "fraction"),
        ("wait", "wait_sum", "wait_observations", "minutes"),
    ):
        daily["outcome"] = (daily[n] / daily[d]).where(daily[d] > 0)
        if name == "capacity":
            daily["outcome"] = daily.outcome.where(daily.unknown_capacity_events == 0)
        rows.extend(_comparative_rows(daily, "outcome", d, f"dining_{name}", unit))
    rows.extend(dining_rating_comparison(ratings).to_dict("records"))
    return pd.DataFrame(rows)


def dining_rating_comparison(ratings):
    data = ratings[ratings.revenue_center == DINING].copy()
    data["csat"] = pd.to_numeric(data.csat)
    data = data[data.csat.between(1, 5)]
    keys = ["ship_id", "sailing_key", "itinerary_key", "date_key", "day_type"]
    daily = data.groupby(keys, as_index=False).agg(
        csat=("csat", "mean"), rating_count=("csat", "size"))
    rows = _comparative_rows(daily, "csat", "rating_count", "dining_csat", "points",
                             minimum=200)
    raw = data.assign(rating_weight=1)
    sensitivity = dining_did(raw, outcome="csat", weight="rating_weight",
                             minimum_per_cell=200, two_way=True)
    rows.append(metric("dining_csat_did_two_way", "points", **sensitivity,
                       grain="valid venue rating", method="Two-way guest/sailing clustered DID",
                       scope="Dawn versus Horizon, shared itinerary support",
                       limitation="Observational; sensitivity for repeated guest dependence."))
    horizon = data[data.ship_id == "horizon"].copy()
    horizon["post"] = horizon.date_key >= ONSET
    cell_clusters = horizon.groupby("post").sailing_key.nunique()
    point, lo, hi, na, nb, nclusters = grouped_difference(
        horizon, outcome="csat", group="post", treated=True, control=False)
    if len(cell_clusters) != 2 or cell_clusters.min() < 12:
        point = lo = hi = None
    # The raw within-Horizon comparison is separate from the adjusted Dawn comparison.
    key = horizon.ship_key.iloc[0] if not horizon.empty else None
    rows.append(metric("horizon_dining_csat_post_minus_pre", "points", estimate=point,
                       lower=lo, upper=hi, sample_size=na + nb, treated_n=na,
                       comparison_n=nb, sailing_clusters=nclusters, ship_key=key,
                       grain="valid venue rating", scope="Horizon Specialty Dining",
                       method="Unadjusted period difference, sailing-cluster bootstrap",
                       limitation="Requires 200 ratings and 12 sailings in each period; "
                                  "composition and survey selection may differ."))
    return pd.DataFrame(rows)

"""Commercial intelligence, data profiling and exact financial summaries."""

import calendar
from math import ceil

import numpy as np
import pandas as pd

from analysis.common import read_frame
from analysis.revenue_guest import queries as q
from analysis.revenue_guest.reporting import SEGMENTS, groups, middle, total
from analysis.revenue_guest.statistics import DRAWS, SEED, metric, ratio, spa_yield


def inventory(context):
    evidence = context.metadata.get("build_evidence", context.metadata)
    rows = []
    for source, counts in sorted(evidence.get("row_counts", {}).items()):
        for layer, field in (("source_raw", "raw"), ("staging", "included"),
                             ("excluded", "excluded"), ("corrected_included", "corrected_included")):
            value = counts.get(field)
            rows.append(dict(layer=layer, relation=source, row_count=value,
                             status="observed" if value is not None else "unavailable"))
    if not rows:
        rows.append(dict(layer="source/staging", relation=None, row_count=None,
                         status="unavailable"))
    rows.extend(q.published_counts(context).assign(layer="published", status="observed")
                .to_dict("records"))
    return pd.DataFrame(rows)


def quality_evidence(context, controls):
    evidence = context.metadata.get("build_evidence", context.metadata)
    rows = []
    for item in evidence.get("quality_outcomes", []):
        rows.append(dict(rule_id=item["rule_id"], source=item.get("source"),
                         outcome=item["outcome"], affected_count=item.get("affected_count"),
                         unresolved_count=item.get("unresolved_count"),
                         evidence_scope="accepted build staging dispositions"))
    # Optional explicitly owner-supplied rule-level test receipts; never infer pass
    # from an absent exception row or from the mere fact that a build was accepted.
    for item in context.metadata.get("quality_tests", []):
        rows.append(dict(rule_id=item["rule_id"], source=item.get("source"),
                         outcome=item["outcome"], affected_count=item.get("affected_count"),
                         unresolved_count=item.get("unresolved_count"),
                         evidence_scope=item.get("evidence_scope", "owner-exported test receipt"),
                         evidence_reference=item.get("evidence_reference")))
    warehouse = read_frame("select * from marts.mart_warehouse_quality", context=context)
    violation_measures = {
        "financial_lifecycle_violation", "invalid_loyalty_intervals",
        "missing_or_multiple_current_versions",
    }
    for item in warehouse.to_dict("records"):
        count = item["evidence_count"]
        outcome = ("passed" if count == 0 else "failed") if (
            item["measure"] in violation_measures) else "observed"
        rows.append(dict(rule_id=item["rule_id"], source=item["measure"],
                         ship_key=item["ship_key"], outcome=outcome, affected_count=count,
                         evidence_scope="published warehouse measure"))
    for rule, control in (("Q11", "budget_allocation"), ("Q12", "financial_posting")):
        row = controls.loc[controls.control_id == control].iloc[0]
        rows.append(dict(rule_id=rule, source=control, outcome=row.status,
                         affected_count=row.exception_count,
                         evidence_scope="notebook reconciliation"))
    for number in range(1, 15):
        rule = f"Q{number}"
        if not any(row["rule_id"] == rule for row in rows):
            rows.append(dict(rule_id=rule, source=None,
                             outcome="untested" if rule == "Q14" else "unavailable",
                             affected_count=None, evidence_scope=(
                                 "not exercised in this accepted load; no separate rejection receipt"
                                 if rule == "Q14" else "no rule-level receipt supplied")))
    return pd.DataFrame(rows).sort_values("rule_id", key=lambda s: s.str[1:].astype(int))


def reconciliation(context, fleet, days, guests):
    pcd = read_frame(q.PCD_CONTROL, context=context).iloc[0]
    finance = read_frame(q.FINANCIAL_CONTROL, context=context).iloc[0]
    budget = read_frame(q.BUDGET_CONTROL, context=context).iloc[0]
    base = fleet.iloc[0]
    rows = []

    def check(name, observed, expected, exceptions=0):
        supported = observed is not None and expected is not None
        rows.append(dict(control_id=name, observed=observed, expected=expected,
                         difference=observed - expected if supported else None,
                         exception_count=exceptions,
                         status=("passed" if observed == expected and exceptions == 0
                                 else "failed") if supported else "unavailable"))

    check("detail_vs_bi_pcd", pcd.detail_pcd, pcd.aggregate_pcd)
    check("detail_vs_sailing_pcd", pcd.detail_pcd, pcd.sailing_pcd)
    check("detail_vs_eligible_guest_pcd", pcd.detail_pcd, total(guests.pcd))
    check("daily_service_revenue", total(days.net_revenue), base.net_revenue)
    check("net_revenue_identity", base.net_revenue,
          base.gross_sales - base.discount_amount - base.refund_amount + base.net_adjustment)
    for fact, posting in (("net_revenue", "service_net_revenue"),
                          ("recognized_cogs", "service_cogs"),
                          ("other_variable_cost", "service_variable_cost"),
                          ("tax_collected", "service_tax")):
        check(f"recognized_{fact}", base[fact], finance[posting])
    check("financial_posting", finance.net_difference, 0, finance.unmatched_groups)
    for name in ("tax_difference", "cost_difference", "variable_difference"):
        check(f"posting_{name}", finance[name], 0)
    check("budget_allocation", budget.allocated_cents if budget.budget_keys else None,
          budget.expected_cents if budget.budget_keys else None, budget.unmatched_keys)
    return pd.DataFrame(rows)


def coverage(days, guests):
    result = []
    for scope in ((), ("ship_key", "ship_id")):
        for keys, block in groups(days, scope):
            population = guests if not keys else guests[guests.ship_key == keys["ship_key"]]
            result.append(dict(**keys, first_service_date=block.date_key.min(),
                               last_service_date=block.date_key.max(),
                               sailing_count=block.sailing_key.nunique(),
                               ship_count=block.ship_key.nunique(),
                               eligible_guest_sailings=len(population),
                               guest_count=population.guest_key.nunique(),
                               operational_day_rows=len(block)))
    return pd.DataFrame(result)


def missingness(frame, relation, fields):
    return [dict(relation=relation, field=field, row_count=len(frame),
                 missing_count=int(frame[field].isna().sum()),
                 missing_fraction=ratio(int(frame[field].isna().sum()), len(frame)),
                 status="observed" if len(frame) else "unavailable")
            for field in fields]


def commercial_metrics(revenue, days, guests, scope):
    """Financial totals use exact cents; ratios recompute from supported bases."""
    keys = [expression.split(".")[-1] if " as " not in expression else expression.split(" as ")[-1]
            for expression in q.REVENUE_SCOPES[scope]]
    eligible_keys = [key for key in keys if key in ("ship_key", "sailing_key")]
    day_supported = scope in ("fleet", "ship", "sailing", "month", "day_type", "center", "venue")
    penetration_supported = scope in ("fleet", "ship", "sailing", "center", "venue", "product")
    apcd_supported = scope in ("fleet", "ship", "sailing", "month", "day_type")
    daily_keys = [key for key in keys if key in ("ship_key", "sailing_key", "month", "day_type")]
    data = days.assign(month=days.date_key.str[:7])
    # Retain zero-transaction ship, sailing and operational periods.
    if keys and scope in ("ship", "sailing", "month", "day_type"):
        population = data[keys].drop_duplicates()
        revenue = population.merge(revenue, how="left", on=keys)
        value_cols = [c for c in revenue if c not in keys]
        for col in value_cols:
            revenue[col] = revenue[col].where(revenue[col].notna(), 0)
    daily_totals = {
        tuple(k.values()): (total(block.pcd), total(block.apcd), len(block))
        for k, block in groups(data, daily_keys)
    } if day_supported else {}
    eligible_totals = {
        tuple(k.values()): len(block) for k, block in groups(guests, eligible_keys)
    } if penetration_supported else {}
    rows = []
    for item in revenue.to_dict("records"):
        dimensions = {key: item[key] for key in keys}
        n = item["net_revenue"]
        gp = n - item["recognized_cogs"]
        cm = gp - item["other_variable_cost"]
        pcd, apcd, day_count = daily_totals.get(
            tuple(item[key] for key in daily_keys), (None, None, None))
        eligible = eligible_totals.get(tuple(item[key] for key in eligible_keys))
        common = dict(**dimensions, scope=scope, grain=" × ".join(keys) or "fleet",
                      scope_label=scope)

        def add(name, unit, numerator, denominator=None, point=None, limitation="", sample=None):
            rows.append(metric(name, unit, numerator, denominator, estimate=point,
                               sample_size=item["events"] if sample is None else sample,
                               limitation=limitation, **common))

        for name, value in (("net_revenue", n), ("gross_profit", gp),
                            ("contribution_margin", cm), ("gross_sales", item["gross_sales"]),
                            ("discount_amount", item["discount_amount"]),
                            ("refund_amount", item["refund_amount"]),
                            ("sales_after_discounts", item["gross_sales"] - item["discount_amount"]),
                            ("tax_collected", item["tax_collected"]),
                            ("cogs", item["recognized_cogs"])):
            add(name, "USD", value, point=value)
        add("contribution_margin_pct", "fraction", cm, n, ratio(cm, n))
        if day_supported:
            add("revenue_per_pcd", "USD/guest-day", n, pcd, ratio(n, pcd),
                "Center/venue uses the whole eligible ship denominator." if
                scope in ("center", "venue") else "", sample=pcd)
        else:
            add("revenue_per_pcd", "USD/guest-day", n, limitation="Unsupported denominator scope.")
        if apcd_supported:
            add("pcd", "guest-days", pcd, point=pcd, sample=day_count)
            add("apcd", "berth-days", apcd, point=apcd, sample=day_count)
            add("occupancy_pct", "fraction", pcd, apcd, ratio(pcd, apcd), sample=day_count)
            add("revenue_per_apcd", "USD/berth-day", n, apcd, ratio(n, apcd), sample=apcd)
        if penetration_supported:
            add("penetration", "fraction", item["purchasers"], eligible,
                ratio(item["purchasers"], eligible), sample=eligible)
            add("spend_per_spender", "USD/guest-sailing", n, item["purchasers"],
                ratio(n, item["purchasers"]), sample=item["purchasers"])
        add("atv", "USD/receipt", n, item["receipts"], ratio(n, item["receipts"]),
            sample=item["receipts"])
    return pd.DataFrame(rows)


def budget_metrics(base):
    scopes = ((), ("ship_key",), ("ship_key", "sailing_key"),
              ("ship_key", "revenue_center_key"), ("ship_key", "month"),
              ("ship_key", "month", "revenue_center_key"),
              ("ship_key", "sailing_key", "revenue_center_key"), ("month",))
    rows = []
    for keys in scopes:
        for dimensions, block in groups(base, keys):
            actual, allocated = total(block.net_revenue), total(block.allocated_amount)
            expected, covered, invalid = (int(block[key].sum()) for key in
                                          ("expected_days", "covered_days", "invalid_days"))
            supported = expected > 0 and expected == covered and invalid == 0
            amount = allocated if supported else None
            rows.append(metric("revenue_vs_budget_pct", "fraction", actual, amount,
                               estimate=ratio(actual, amount, change=True),
                               sample_size=expected, covered_days=covered, invalid_days=invalid,
                               variance_usd=actual - amount if amount is not None else None,
                               budget_version="approved-v1", **dimensions,
                               grain=" × ".join(keys) or "fleet",
                               scope="approved-v1, issue date <= cutoff, service period",
                               limitation="All planned day/center cells must have one version; "
                                          "actual includes service revenue on debark dates."))
    return pd.DataFrame(rows)


def yoy_metrics(days, cutoff):
    """Compare complete observed calendar months, requiring equivalent calendar length."""
    rows = []
    cutoff = pd.Timestamp(cutoff)
    data = days.assign(month=days.date_key.str[:7])
    bounds = data.groupby("ship_key").date_key.agg(["min", "max"])
    monthly = data.groupby(["ship_key", "month"]).net_revenue.sum().to_dict()

    def complete(ship, period):
        lower, upper = bounds.loc[ship, ["min", "max"]]
        return (pd.Timestamp(lower) <= period.start_time
                and pd.Timestamp(upper) >= period.end_time.normalize()
                and cutoff >= period.end_time.normalize())

    all_months = sorted(data.month.unique())
    for month in all_months:
        current = pd.Period(month, freq="M")
        prior = current - 12
        comparable = (calendar.monthrange(current.year, current.month)[1]
                      == calendar.monthrange(prior.year, prior.month)[1])
        for ship in bounds.index:
            valid = comparable and complete(ship, current) and complete(ship, prior)
            actual = monthly.get((ship, month), 0) if valid else None
            previous = monthly.get((ship, str(prior)), 0) if valid else None
            rows.append(metric("revenue_yoy_pct", "fraction", actual, previous,
                               estimate=ratio(actual, previous, change=True),
                               ship_key=ship, month=month, prior_month=str(prior),
                               grain="ship × month", scope="complete equivalent calendar months",
                               limitation="Conservative bounds from observed service dates; "
                                          "no positive prior baseline means unsupported."))
        ships = list(bounds.index)
        valid = comparable and all(complete(ship, current) and complete(ship, prior)
                                   for ship in ships)
        actual = sum(monthly.get((ship, month), 0) for ship in ships) if valid else None
        previous = sum(monthly.get((ship, str(prior)), 0) for ship in ships) if valid else None
        rows.append(metric("revenue_yoy_pct", "fraction", actual, previous,
                           estimate=ratio(actual, previous, change=True),
                           ship_key=None, month=month, prior_month=str(prior),
                           grain="fleet × month", scope="same fleet, complete calendar months",
                           limitation="No comparison for partial or unequal-length months."))
    return pd.DataFrame(rows)


def spend_distribution(guests):
    rows = []
    for keys, block in groups(guests, ("ship_key",)):
        values = block.net_revenue
        bands = [
            ("negative", values < 0), ("zero", values == 0),
            ("0–100", (values > 0) & (values <= 100)),
            ("100–250", (values > 100) & (values <= 250)),
            ("250–500", (values > 250) & (values <= 500)),
            ("500–1000", (values > 500) & (values <= 1000)),
            ("over 1000", values > 1000),
        ]
        for band, selected in bands:
            count = int(selected.sum())
            rows.append(metric("guest_spend_band_share", "fraction", count, len(block),
                               estimate=ratio(count, len(block)), sample_size=len(block),
                               spend_band=band, **keys, grain="ship × guest-sailing spend band",
                               scope="eligible guest-sailings"))
    return pd.DataFrame(rows)


def segment_metrics(guests):
    rows = []
    for segment in SEGMENTS:
        for scope in ((segment,), ("ship_key", segment)):
            for keys, block in groups(guests, scope):
                population = len(block)
                spend = total(block.net_revenue)
                pcd = total(block.pcd)
                purchaser = int(block.purchaser.sum())
                zero = int((block.net_revenue == 0).sum())
                pre = int(block.precruise.sum())
                values = sorted(block.net_revenue.dropna())
                common = dict(ship_key=keys.get("ship_key"), segment_type=segment,
                              segment_key=keys[segment], sample_size=population,
                              grain=" × ".join(scope), scope="eligible embarkation cohort")
                for name, unit, n, d, point in [
                    ("net_revenue", "USD", spend, None, spend),
                    ("pcd", "guest-days", pcd, None, pcd),
                    ("revenue_per_pcd", "USD/guest-day", spend, pcd, ratio(spend, pcd)),
                    ("mean_guest_spend", "USD/guest-sailing", spend, population,
                     ratio(spend, population)),
                    ("median_guest_spend", "USD/guest-sailing", None, None,
                     middle(block.net_revenue)),
                    ("penetration", "fraction", purchaser, population, ratio(purchaser, population)),
                    ("zero_net_spend_rate", "fraction", zero, population, ratio(zero, population)),
                    ("nonpurchaser_rate", "fraction", population - purchaser, population,
                     ratio(population - purchaser, population)),
                    ("precruise_purchase_rate", "fraction", pre, population, ratio(pre, population)),
                    ("guest_spend_p90", "USD/guest-sailing", None, None,
                     values[ceil(.9 * len(values)) - 1] if values else None),
                ]:
                    rows.append(metric(name, unit, n, d, estimate=point, **common))
    return pd.DataFrame(rows)


def standardized_segments(guests):
    """Pairwise matched sailing standardization; reference is largest eligible segment."""
    rows = []
    for segment in SEGMENTS:
        population = guests.groupby(segment, observed=True).size().sort_values(
            ascending=False, kind="stable")
        if population.empty:
            continue
        reference = population.index[0]
        aggregate = guests.groupby(["sailing_key", segment], observed=True).agg(
            revenue=("net_revenue", "sum"), pcd=("pcd", "sum"), guests=("guest_key", "size")
        ).reset_index()
        baseline = aggregate[aggregate[segment] == reference]
        for level in population.index:
            if level == reference:
                continue
            paired = aggregate[aggregate[segment] == level].merge(
                baseline, on="sailing_key", suffixes=("_segment", "_reference"))
            paired = paired[(paired.guests_segment >= 10) & (paired.guests_reference >= 10)
                            & (paired.pcd_segment > 0) & (paired.pcd_reference > 0)]
            point = low = high = None
            if len(paired) >= 12:
                weights = np.minimum(paired.pcd_segment.astype(float),
                                     paired.pcd_reference.astype(float)).to_numpy()
                difference = (paired.revenue_segment.astype(float) / paired.pcd_segment.astype(float)
                              - paired.revenue_reference.astype(float)
                              / paired.pcd_reference.astype(float)).to_numpy()
                point = float(np.average(difference, weights=weights))
                rng = np.random.default_rng(SEED)
                ids = rng.integers(len(weights), size=(DRAWS, len(weights)))
                draws = np.sum(difference[ids] * weights[ids], axis=1) / weights[ids].sum(axis=1)
                low, high = np.quantile(draws, [0.025, 0.975])
            rows.append(metric("matched_segment_yield_difference", "USD/guest-day",
                               estimate=point, lower=low, upper=high, sample_size=len(paired),
                               segment_type=segment, segment_key=level,
                               reference_segment_key=reference,
                               sailing_clusters=len(paired), grain="segment × reference",
                               method="Matched sailing, minimum PCD weights, cluster bootstrap",
                               scope="fleet common sailing support",
                               limitation="Adjusts sailing composition, not all guest covariates; "
                                          "minimum 10 guests per level/day cohort and 12 sailings."))
    return pd.DataFrame(rows)


def cross_sell(guests):
    rows = []
    for scope in ((), ("ship_key",)):
        for keys, block in groups(guests, scope):
            for first, second in (("spa", "dining"), ("retail", "photo")):
                both = int((block[first] & block[second]).sum())
                opportunity = int((block[first] & ~block[second]).sum())
                rows.append(metric("cross_sell_rate", "fraction", both, len(block),
                                   estimate=ratio(both, len(block)), sample_size=len(block),
                                   first_center=first, second_center=second,
                                   first_only_guest_sailings=opportunity, **keys,
                                   grain="eligible cohort × declared complementary pair",
                                   scope="all eligible guest-sailings",
                                   limitation="Observed overlap and first-only guests; not lift."))
    return pd.DataFrame(rows)


def spa_comparison(days):
    population = days[days.day_type.isin(["sea", "port"]) & (days.pcd > 0)].copy()
    rows = []
    for scope in (("day_type",), ("ship_key", "day_type")):
        for keys, block in groups(population, scope):
            revenue, pcd = total(block.spa_net_revenue), total(block.pcd)
            rows.append(metric("spa_revenue_per_pcd", "USD/guest-day", revenue, pcd,
                               estimate=ratio(revenue, pcd), sample_size=len(block), **keys,
                               grain=" × ".join(scope), scope="eligible spa service days"))
    sea = population[population.day_type == "sea"]
    port = population[population.day_type == "port"]
    a = ratio(total(sea.spa_net_revenue), total(sea.pcd))
    b = ratio(total(port.spa_net_revenue), total(port.pcd))
    rows.append(metric("spa_unadjusted_sea_port_yield_change", "fraction", a, b,
                       estimate=ratio(a, b, change=True), sample_size=len(population),
                       grain="fleet", scope="sea/port eligible service dates"))
    rows.append(spa_yield(population.rename(columns={"net_revenue": "fleet_net_revenue",
                                                     "spa_net_revenue": "net_revenue"})))
    return pd.DataFrame(rows)

def purchase_summary(guests):
    rows = []
    for scope in ((), ("ship_key",), ("ship_key", "sailing_key")):
        for keys, block in groups(guests, scope):
            n = len(block)
            for name, count in (
                ("precruise_purchase_rate", int(block.precruise.sum())),
                ("penetration", int(block.purchaser.sum())),
                ("zero_net_spend_rate", int((block.net_revenue == 0).sum())),
            ):
                rows.append(metric(name, "fraction", count, n, estimate=ratio(count, n),
                                   sample_size=n, **keys, grain=" × ".join(scope) or "fleet",
                                   scope="all eligible guest-sailings",
                                   limitation="Pre-cruise purchase refers to recognized positive "
                                              "purchases with purchase timestamp before embarkation."))
    return pd.DataFrame(rows)


def date_coverage(context):
    sql = """
        select 'purchase' as date_role, min(purchase_date_key)::text as first_date,
            max(purchase_date_key)::text as last_date, count(purchase_date_key) as observed_count
            from marts.fct_transaction_line
        union all select 'service', min(service_date_key), max(service_date_key),
            count(service_date_key) from marts.fct_transaction_line
        union all select 'posting', min(posting_date_key), max(posting_date_key),
            count(posting_date_key) from marts.fct_transaction_line
        union all select 'survey receipt', min(received_date_key), max(received_date_key),
            count(received_date_key) from marts.fct_survey_response
        union all select 'operational day', min(date_key), max(date_key),
            count(date_key) from marts.fct_sailing_day
        union all select 'sailing embarkation', min(embark_date_key), max(embark_date_key),
            count(embark_date_key) from marts.dim_sailing
    """
    return read_frame(sql, context=context)


def published_missingness(context):
    fields = {
        "fct_transaction_line": ("receipt_id", "original_sale_line_id", "purchase_date_key",
                                 "hour_key", "net_revenue", "venue_key", "product_key"),
        "fct_survey_response": ("recommendation_score", "overall_csat", "received_at"),
        "fct_venue_rating": ("csat", "issue_type_key", "severity"),
        "mart_venue_operations": ("wait_minutes", "available_capacity", "planned_capacity",
                                  "reservations_requested", "reservations_fulfilled"),
    }
    rows = []
    for relation, columns in fields.items():
        counts = ", ".join(f"count({column}) as {column}" for column in columns)
        row = read_frame(f"select count(*) as row_count, {counts} from marts.{relation}",
                         context=context).iloc[0]
        for column in columns:
            count = row.row_count - row[column]
            rows.append(dict(relation=relation, field=column, row_count=row.row_count,
                             missing_count=count, missing_fraction=ratio(count, row.row_count),
                             status="observed" if row.row_count else "unavailable",
                             limitation="Null can be structurally valid; not an automatic defect."))
    return rows

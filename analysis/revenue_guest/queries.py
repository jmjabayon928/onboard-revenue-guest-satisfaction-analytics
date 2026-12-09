"""Approved-mart SQL at explicit grains; no source truth or raw/control access."""

from analysis.common import read_frame

DIMENSIONS = (
    "date", "hour", "ship", "sailing", "itinerary", "itinerary_day", "guest", "guest_version",
    "venue", "revenue_center", "product", "campaign", "promotion", "channel", "cabin_category",
    "party_type", "budget_version", "issue_type", "loyalty_tier",
)
FACTS = (
    "transaction_line", "sailing_day", "guest_cruise_day", "guest_sailing", "survey_response",
    "venue_rating", "budget_allocated", "campaign_exposure", "promotion_evaluation",
)
VIEWS = (
    "bi_pcd_aggregate", "venue_labels", "product_labels", "promotion_labels",
    "sailing_day_context", "venue_operations", "financial_posting_daily", "budget_reconciliation",
    "warehouse_quality", "promotion_assignment_observations", "promotion_comparison_status",
)
PUBLISHED = tuple(f"dim_{d}" for d in DIMENSIONS) + tuple(
    f"fct_{f}" for f in FACTS
) + tuple(f"mart_{v}" for v in VIEWS)


OPTIONAL_PUBLISHED = (
    "mart_financial_recognition_vintage",
    "mart_promotion_measurement",
)


def published_counts(context):
    """Count required marts and only the two explicitly approved optional relations."""
    presence = read_frame(
        "select pg_catalog.to_regclass(%s) is not null as vintage_present, "
        "pg_catalog.to_regclass(%s) is not null as measurement_present",
        tuple(f"marts.{relation}" for relation in OPTIONAL_PUBLISHED),
        context=context,
    ).iloc[0]
    relations = PUBLISHED + tuple(
        relation for relation, present in zip(OPTIONAL_PUBLISHED, presence, strict=True)
        if present
    )
    sql = " union all ".join(
        f"select '{relation}' as relation, count(*) as row_count from marts.{relation}"
        for relation in relations
    )
    # A present but unreadable relation, or a missing required relation, is an error.
    return read_frame(sql, context=context)


DAY = """
with revenue as (
    select sailing_key, service_date_key as date_key,
        sum(net_revenue) as net_revenue,
        sum(net_revenue - recognized_cogs) as gross_profit,
        sum(net_revenue - recognized_cogs - other_variable_cost) as contribution_margin,
        sum(net_revenue) filter (where c.revenue_center = 'Spa') as spa_net_revenue,
        sum(net_revenue) filter (where c.revenue_center = 'Specialty Dining') as dining_net_revenue
    from marts.fct_transaction_line t
    join marts.dim_revenue_center c using (revenue_center_key)
    group by sailing_key, service_date_key
)
select d.*, s.itinerary_key, h.ship_id,
    coalesce(r.net_revenue, 0)::numeric as net_revenue,
    coalesce(r.gross_profit, 0)::numeric as gross_profit,
    coalesce(r.contribution_margin, 0)::numeric as contribution_margin,
    coalesce(r.spa_net_revenue, 0)::numeric as spa_net_revenue,
    coalesce(r.dining_net_revenue, 0)::numeric as dining_net_revenue
from marts.fct_sailing_day d
join marts.dim_sailing s using (sailing_key)
join marts.dim_ship h on h.ship_key = d.ship_key
left join revenue r on r.sailing_key = d.sailing_key and r.date_key = d.date_key
"""

BUDGET = """
with budget as (
    select b.sailing_key, b.date_key, b.revenue_center_key,
        count(*) as version_rows, sum(b.allocated_amount) as amount
    from marts.fct_budget_allocated b
    join marts.dim_budget_version v using (budget_version_key)
    where v.budget_version = 'approved-v1' and v.version_type = 'approved'
        and v.issue_date <= %s::date
    group by b.sailing_key, b.date_key, b.revenue_center_key
), revenue as (
    select sailing_key, service_date_key as date_key, revenue_center_key,
        sum(net_revenue) as amount
    from marts.fct_transaction_line
    group by sailing_key, service_date_key, revenue_center_key
), days as (
    select d.*, x.eligible_cruise_day and x.day_type <> 'debark'
        and x.planned_guest_count > 0 as planned
    from marts.fct_sailing_day d
    join marts.mart_sailing_day_context x using (sailing_key, date_key)
)
select d.ship_key, d.sailing_key, left(d.date_key, 7) as month,
    c.revenue_center_key, c.revenue_center,
    sum(coalesce(r.amount, 0)) as net_revenue,
    sum(coalesce(b.amount, 0)) as allocated_amount,
    count(*) filter (where d.planned) as expected_days,
    count(*) filter (where d.planned and b.version_rows = 1) as covered_days,
    count(*) filter (where b.version_rows > 1 or
        (not d.planned and b.version_rows is not null)) as invalid_days
from days d cross join marts.dim_revenue_center c
left join budget b on b.sailing_key = d.sailing_key and b.date_key = d.date_key
    and b.revenue_center_key = c.revenue_center_key
left join revenue r on r.sailing_key = d.sailing_key and r.date_key = d.date_key
    and r.revenue_center_key = c.revenue_center_key
group by d.ship_key, d.sailing_key, left(d.date_key, 7), c.revenue_center_key, c.revenue_center
"""

# Every dynamic expression is selected from this fixed map, never external input.
REVENUE_SCOPES = {
    "fleet": (),
    "ship": ("t.ship_key",),
    "sailing": ("t.ship_key", "t.sailing_key"),
    "center": ("t.ship_key", "t.revenue_center_key"),
    "venue": ("t.ship_key", "t.venue_key"),
    "product": ("t.ship_key", "t.product_key"),
    "day_hour": ("t.ship_key", "d.day_type", "t.hour_key"),
    "day_type": ("t.ship_key", "d.day_type"),
    "month": ("t.ship_key", "left(t.service_date_key, 7) as month"),
}


def revenue_by(context, scope):
    fields = REVENUE_SCOPES[scope]
    select = ", ".join(fields) + ", " if fields else ""
    group = "group by " + ", ".join(str(i + 1) for i in range(len(fields))) if fields else ""
    sql = f"""
        select {select} count(*) as events,
            coalesce(sum(t.gross_sales), 0) as gross_sales,
            coalesce(sum(t.discount_amount), 0) as discount_amount,
            coalesce(sum(t.refund_amount), 0) as refund_amount,
            coalesce(sum(t.net_adjustment), 0) as net_adjustment,
            coalesce(sum(t.net_revenue), 0) as net_revenue,
            coalesce(sum(t.recognized_cogs), 0) as recognized_cogs,
            coalesce(sum(t.other_variable_cost), 0) as other_variable_cost,
            coalesce(sum(t.tax_collected), 0) as tax_collected,
            count(distinct t.receipt_id) filter (where t.completed_sale_receipt) as receipts,
            count(distinct (t.guest_key, t.sailing_key)) filter (
                where t.positive_completed_purchase and g.eligible) as purchasers
        from marts.fct_transaction_line t
        join marts.fct_guest_sailing g using (guest_key, sailing_key)
        join marts.fct_sailing_day d on d.sailing_key = t.sailing_key
            and d.date_key = t.service_date_key
        {group}
    """
    return read_frame(sql, context=context)


GUEST = """
with pcd as (
    select guest_key, sailing_key, count(*) as pcd
    from marts.fct_guest_cruise_day
    group by guest_key, sailing_key
), purchases as (
    select t.guest_key, t.sailing_key,
        bool_or(t.purchase_at < s.embark_at and t.positive_completed_purchase) as precruise,
        bool_or(c.revenue_center = 'Spa' and t.positive_completed_purchase) as spa,
        bool_or(c.revenue_center = 'Specialty Dining'
            and t.positive_completed_purchase) as dining,
        bool_or(c.revenue_center = 'Retail' and t.positive_completed_purchase) as retail,
        bool_or(c.revenue_center = 'Photo' and t.positive_completed_purchase) as photo
    from marts.fct_transaction_line t
    join marts.dim_sailing s using (sailing_key)
    join marts.dim_revenue_center c using (revenue_center_key)
    group by t.guest_key, t.sailing_key
)
select g.*, s.itinerary_key, s.embark_date_key, s.debark_date_key,
    coalesce(p.pcd, 0) as pcd,
    coalesce(t.precruise, false) as precruise,
    coalesce(t.spa, false) as spa, coalesce(t.dining, false) as dining,
    coalesce(t.retail, false) as retail, coalesce(t.photo, false) as photo
from marts.fct_guest_sailing g
join marts.dim_sailing s using (sailing_key)
left join pcd p using (guest_key, sailing_key)
left join purchases t using (guest_key, sailing_key)
where g.eligible
"""

SURVEY = """
select g.guest_key, g.sailing_key, g.ship_key, g.net_revenue, g.purchaser,
    g.survey_responded, g.embark_loyalty_tier_key, g.cabin_category_key,
    g.party_type_key, g.channel_key, d.itinerary_key, d.embark_date_key,
    d.debark_date_key, s.response_id, s.recommendation_score, s.overall_csat,
    s.any_issue, s.issue_count, s.received_at
from marts.fct_guest_sailing g
join marts.dim_sailing d using (sailing_key)
left join marts.fct_survey_response s using (guest_key, sailing_key)
where g.eligible
"""

VENUE_RATING = """
select v.*, h.ship_id, d.itinerary_key, d.day_type, d.date_key,
    c.revenue_center_key, c.revenue_center, s.embark_date_key, i.issue_category
from marts.fct_venue_rating v
join marts.dim_venue e using (venue_key)
join marts.dim_revenue_center c using (revenue_center_key)
join marts.dim_ship h on h.ship_key = v.ship_key
join marts.dim_sailing s on s.sailing_key = v.sailing_key
join marts.mart_sailing_day_context d on d.sailing_key = v.sailing_key
    and d.operational_date = v.rated_service_date
left join marts.dim_issue_type i using (issue_type_key)
"""

OPERATIONS = """
select o.ship_key, h.ship_id, o.sailing_key, d.itinerary_key, o.venue_key,
    c.revenue_center_key, c.revenue_center, o.date_key, d.day_type,
    count(*) as operation_events,
    sum(o.available_capacity) as available_capacity, sum(o.planned_capacity) as planned_capacity,
    sum(o.reservations_requested) as requested, sum(o.reservations_fulfilled) as fulfilled,
    sum(o.lost_reservations) as lost,
    sum(o.wait_minutes) as wait_sum, count(o.wait_minutes) as wait_observations,
    sum(extract(epoch from (o.end_at - o.start_at)) / 3600)
        filter (where o.available_capacity > 0) as capacity_positive_hours,
    count(*) filter (where o.available_capacity is null) as unknown_capacity_events
from marts.mart_venue_operations o
join marts.dim_venue v using (venue_key)
join marts.dim_revenue_center c using (revenue_center_key)
join marts.dim_ship h on h.ship_key = o.ship_key
join marts.mart_sailing_day_context d on d.sailing_key = o.sailing_key
    and d.date_key = o.date_key
where o.date_key <= %s
group by o.ship_key, h.ship_id, o.sailing_key, d.itinerary_key, o.venue_key,
    c.revenue_center_key, c.revenue_center, o.date_key, d.day_type
"""

PCD_CONTROL = """
select
    (select count(*) from marts.fct_guest_cruise_day) as detail_pcd,
    (select coalesce(sum(pcd), 0) from marts.mart_bi_pcd_aggregate) as aggregate_pcd,
    (select coalesce(sum(pcd), 0) from marts.fct_sailing_day) as sailing_pcd,
    (select coalesce(sum(apcd), 0) from marts.fct_sailing_day) as apcd
"""

FINANCIAL_CONTROL = """
select
    coalesce(sum(service_net_revenue), 0) as service_net_revenue,
    coalesce(sum(service_cogs), 0) as service_cogs,
    coalesce(sum(service_variable_cost), 0) as service_variable_cost,
    coalesce(sum(service_tax), 0) as service_tax,
    coalesce(sum(posting_net_amount - service_net_revenue - explained_net_difference), 0)
        as net_difference,
    coalesce(sum(posting_tax_amount - service_tax - explained_tax_difference), 0)
        as tax_difference,
    coalesce(sum(posting_cost_basis - service_cogs - explained_cost_difference), 0)
        as cost_difference,
    coalesce(sum(posting_variable_cost - service_variable_cost
        - explained_variable_difference), 0) as variable_difference,
    count(*) filter (where posting_net_amount - service_net_revenue
        is distinct from explained_net_difference
        or posting_tax_amount - service_tax is distinct from explained_tax_difference
        or posting_cost_basis - service_cogs is distinct from explained_cost_difference
        or posting_variable_cost - service_variable_cost
        is distinct from explained_variable_difference) as unmatched_groups
from marts.mart_financial_posting_daily
"""

BUDGET_CONTROL = """
select count(*) as budget_keys, coalesce(sum(expected_cents), 0) as expected_cents,
    coalesce(sum(allocated_cents), 0) as allocated_cents,
    count(*) filter (where source_rows is distinct from 1
        or difference_cents is distinct from 0) as unmatched_keys
from marts.mart_budget_reconciliation
"""

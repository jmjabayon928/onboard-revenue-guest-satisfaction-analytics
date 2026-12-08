{{ config(materialized='table', schema='marts') }}

with drivers as (
    select
        {{ analytics_key(["s.sailing_id"]) }} as sailing_key,
        {{ analytics_key(["s.ship_id"]) }} as ship_key,
        to_char(d.operational_date, 'YYYY-MM-DD') as date_key,
        date_trunc('month', d.operational_date)::date as source_month,
        s.planned_guest_count as planned_pcd
    from {{ ref('stg_itinerary_days') }} as d
    join {{ ref('stg_sailings') }} as s on d.sailing_id = s.sailing_id
    where d.eligible_cruise_day and d.day_type <> 'debark' and s.planned_guest_count > 0
), weights as (
    select *, sum(planned_pcd) over (partition by ship_key, source_month) as total_pcd
    from drivers
), quotas as (
    select
        w.*, b.revenue_center_key, b.budget_version_key,
        b.approved_amount * 100 as source_cents,
        div(b.approved_amount * 100 * w.planned_pcd, w.total_pcd) as base_cents,
        mod(b.approved_amount * 100 * w.planned_pcd, w.total_pcd) as remainder
    from weights as w
    join {{ ref('int_budget_monthly_source') }} as b
        on w.ship_key = b.ship_key and w.source_month = b.month
), ranked as (
    select *,
        row_number() over (partition by ship_key, source_month, revenue_center_key, budget_version_key
            order by remainder desc, sailing_key, date_key) as residual_rank,
        source_cents - sum(base_cents) over (
            partition by ship_key, source_month, revenue_center_key, budget_version_key
        ) as residual_cents
    from quotas
)
select sailing_key, date_key, revenue_center_key, budget_version_key, ship_key, source_month,
    ((base_cents + case when residual_rank <= residual_cents then 1 else 0 end) / 100)::numeric(18,2)
        as allocated_amount,
    planned_pcd
from ranked

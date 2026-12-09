with expected_drivers as (
    select {{ analytics_key(['s.sailing_id']) }} as sailing_key,
        {{ analytics_key(['s.ship_id']) }} as ship_key,
        to_char(d.operational_date, 'YYYY-MM-DD') as date_key,
        date_trunc('month', d.operational_date)::date as source_month,
        s.planned_guest_count as planned_pcd
    from {{ ref('stg_sailings') }} as s
    join {{ ref('stg_itinerary_days') }} as d using (sailing_id)
    where d.eligible_cruise_day and d.day_type <> 'debark' and s.planned_guest_count > 0
), totals as (
    select ship_key, source_month, sum(planned_pcd) as weight
    from expected_drivers group by ship_key, source_month
), quotas as (
    select d.*, b.revenue_center_key, b.budget_version_key, b.approved_amount * 100 as cents,
        floor(b.approved_amount * 100 * d.planned_pcd / t.weight) as floor_cents,
        b.approved_amount * 100 * d.planned_pcd
            - floor(b.approved_amount * 100 * d.planned_pcd / t.weight) * t.weight
            as remainder_numerator
    from expected_drivers as d
    join totals as t using (ship_key, source_month)
    join {{ ref('int_budget_monthly_source') }} as b
        on d.ship_key = b.ship_key and d.source_month = b.month
), ordered as (
    select *,
        row_number() over (partition by ship_key, source_month, revenue_center_key, budget_version_key
            order by remainder_numerator desc, sailing_key, date_key) as priority,
        sum(floor_cents) over (
            partition by ship_key, source_month, revenue_center_key, budget_version_key
        ) as allocated_floor
    from quotas
), expected as (
    select sailing_key, date_key, revenue_center_key, budget_version_key, ship_key, source_month,
        floor_cents + case when priority <= cents - allocated_floor then 1 else 0 end as cents,
        planned_pcd
    from ordered
), actual as (
    select sailing_key, date_key, revenue_center_key, budget_version_key, ship_key, source_month,
        allocated_amount * 100 as cents, planned_pcd
    from {{ ref('fct_budget_allocated') }}
)
(select * from expected except all select * from actual)
union all
(select * from actual except all select * from expected)

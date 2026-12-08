{{ config(materialized='view', schema='marts') }}

with source_totals as (
    select month, ship_key, revenue_center_key, budget_version_key,
        count(*) as source_rows, min(approved_amount) * 100 as expected_cents
    from {{ ref('int_budget_monthly_source') }}
    group by month, ship_key, revenue_center_key, budget_version_key
), allocated as (
    select source_month as month, ship_key, revenue_center_key, budget_version_key,
        sum(allocated_amount) * 100 as allocated_cents, count(*) as allocation_rows
    from {{ ref('fct_budget_allocated') }}
    group by source_month, ship_key, revenue_center_key, budget_version_key
)
select month, ship_key, revenue_center_key, budget_version_key, s.source_rows,
    s.expected_cents, coalesce(a.allocated_cents, 0) as allocated_cents,
    coalesce(a.allocated_cents, 0) - s.expected_cents as difference_cents,
    coalesce(a.allocation_rows, 0) as allocation_rows
from source_totals as s full outer join allocated as a
    using (month, ship_key, revenue_center_key, budget_version_key)

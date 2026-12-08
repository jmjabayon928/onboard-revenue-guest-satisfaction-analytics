with source_totals as (
    select month, ship_key, revenue_center_key, budget_version_key,
        count(*) as source_rows, min(approved_amount) * 100 as expected_cents,
        bool_and(currency = 'USD' and allocation_driver = 'planned_pcd'
            and approved_amount >= 0 and approved_amount * 100 = trunc(approved_amount * 100))
            as source_valid
    from {{ ref('int_budget_monthly_source') }}
    group by month, ship_key, revenue_center_key, budget_version_key
), allocated as (
    select source_month as month, ship_key, revenue_center_key, budget_version_key,
        sum(allocated_amount) * 100 as actual_cents, min(planned_pcd) as minimum_driver
    from {{ ref('fct_budget_allocated') }}
    group by source_month, ship_key, revenue_center_key, budget_version_key
)
select month, ship_key, revenue_center_key, budget_version_key, s.expected_cents,
    a.actual_cents
from source_totals as s full outer join allocated as a
    using (month, ship_key, revenue_center_key, budget_version_key)
where s.source_rows is distinct from 1 or s.source_valid is distinct from true
    or (s.expected_cents <> 0 and a.actual_cents is null)
    or coalesce(a.actual_cents, 0) is distinct from s.expected_cents
    or a.minimum_driver <= 0

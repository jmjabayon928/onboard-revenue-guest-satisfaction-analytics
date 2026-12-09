with duplicate_grain as (
    select sailing_key, date_key, revenue_center_key, budget_version_key
    from {{ ref('fct_budget_allocated') }}
    group by sailing_key, date_key, revenue_center_key, budget_version_key
    having count(*) > 1
), invalid_keys as (
    select m.sailing_key, m.date_key, m.revenue_center_key, m.budget_version_key
    from {{ ref('fct_budget_allocated') }} as m
    left join {{ ref('dim_sailing') }} as d0 on m.sailing_key = d0.sailing_key
    left join {{ ref('dim_date') }} as d1 on m.date_key = d1.date_key
    left join {{ ref('dim_revenue_center') }} as d2 on m.revenue_center_key = d2.revenue_center_key
    left join {{ ref('dim_budget_version') }} as d3 on m.budget_version_key = d3.budget_version_key
    left join {{ ref('dim_ship') }} as d4 on m.ship_key = d4.ship_key
    where m.sailing_key is null
        or m.date_key is null
        or m.revenue_center_key is null
        or m.budget_version_key is null
        or m.ship_key is null
        or m.source_month is null
        or m.allocated_amount is null
        or m.planned_pcd is null
        or (m.sailing_key is not null and d0.sailing_key is null)
        or (m.date_key is not null and d1.date_key is null)
        or (m.revenue_center_key is not null and d2.revenue_center_key is null)
        or (m.budget_version_key is not null and d3.budget_version_key is null)
        or (m.ship_key is not null and d4.ship_key is null)
)
select *, 'duplicate_grain' as violation from duplicate_grain
union all
select *, 'null_or_unmatched_key' as violation from invalid_keys

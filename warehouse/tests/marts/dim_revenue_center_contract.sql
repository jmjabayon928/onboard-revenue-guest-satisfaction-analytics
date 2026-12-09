with duplicate_grain as (
    select revenue_center_key
    from {{ ref('dim_revenue_center') }}
    group by revenue_center_key
    having count(*) > 1
), invalid_keys as (
    select m.revenue_center_key
    from {{ ref('dim_revenue_center') }} as m
    
    where m.revenue_center_key is null
        or m.revenue_center is null
)
select *, 'duplicate_grain' as violation from duplicate_grain
union all
select *, 'null_or_unmatched_key' as violation from invalid_keys

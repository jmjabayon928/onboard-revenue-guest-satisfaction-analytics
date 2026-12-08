with duplicate_grain as (
    select product_key
    from {{ ref('dim_product') }}
    group by product_key
    having count(*) > 1
), invalid_keys as (
    select m.product_key
    from {{ ref('dim_product') }} as m
    left join {{ ref('dim_revenue_center') }} as d0 on m.revenue_center_key = d0.revenue_center_key
    where m.product_key is null
        or m.product_id is null
        or m.revenue_center_key is null
        or m.effective_from is null
        or (m.revenue_center_key is not null and d0.revenue_center_key is null)
)
select *, 'duplicate_grain' as violation from duplicate_grain
union all
select *, 'null_or_unmatched_key' as violation from invalid_keys

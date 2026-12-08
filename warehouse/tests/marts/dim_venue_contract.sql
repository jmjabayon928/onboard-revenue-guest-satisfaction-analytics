with duplicate_grain as (
    select venue_key
    from {{ ref('dim_venue') }}
    group by venue_key
    having count(*) > 1
), invalid_keys as (
    select m.venue_key
    from {{ ref('dim_venue') }} as m
    left join {{ ref('dim_ship') }} as d0 on m.ship_key = d0.ship_key
    left join {{ ref('dim_revenue_center') }} as d1 on m.revenue_center_key = d1.revenue_center_key
    where m.venue_key is null
        or m.venue_id is null
        or m.ship_key is null
        or m.revenue_center_key is null
        or m.effective_from is null
        or (m.ship_key is not null and d0.ship_key is null)
        or (m.revenue_center_key is not null and d1.revenue_center_key is null)
)
select *, 'duplicate_grain' as violation from duplicate_grain
union all
select *, 'null_or_unmatched_key' as violation from invalid_keys

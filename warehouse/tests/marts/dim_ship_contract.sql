with duplicate_grain as (
    select ship_key
    from {{ ref('dim_ship') }}
    group by ship_key
    having count(*) > 1
), invalid_keys as (
    select m.ship_key
    from {{ ref('dim_ship') }} as m
    
    where m.ship_key is null
        or m.ship_id is null
        or m.lower_berths is null
        or m.max_capacity is null
)
select *, 'duplicate_grain' as violation from duplicate_grain
union all
select *, 'null_or_unmatched_key' as violation from invalid_keys

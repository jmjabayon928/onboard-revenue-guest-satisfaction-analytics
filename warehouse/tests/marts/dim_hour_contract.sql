with duplicate_grain as (
    select hour_key
    from {{ ref('dim_hour') }}
    group by hour_key
    having count(*) > 1
), invalid_keys as (
    select m.hour_key
    from {{ ref('dim_hour') }} as m
    
    where m.hour_key is null
        or m.local_hour is null
)
select *, 'duplicate_grain' as violation from duplicate_grain
union all
select *, 'null_or_unmatched_key' as violation from invalid_keys

with duplicate_grain as (
    select guest_key
    from {{ ref('dim_guest') }}
    group by guest_key
    having count(*) > 1
), invalid_keys as (
    select m.guest_key
    from {{ ref('dim_guest') }} as m
    
    where m.guest_key is null
        or m.guest_id is null
        or m.age_band is null
        or m.country_code is null
)
select *, 'duplicate_grain' as violation from duplicate_grain
union all
select *, 'null_or_unmatched_key' as violation from invalid_keys

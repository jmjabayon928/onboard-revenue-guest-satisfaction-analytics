with duplicate_grain as (
    select itinerary_key
    from {{ ref('dim_itinerary') }}
    group by itinerary_key
    having count(*) > 1
), invalid_keys as (
    select m.itinerary_key
    from {{ ref('dim_itinerary') }} as m
    
    where m.itinerary_key is null
        or m.itinerary_id is null
        or m.region is null
        or m.nights is null
)
select *, 'duplicate_grain' as violation from duplicate_grain
union all
select *, 'null_or_unmatched_key' as violation from invalid_keys

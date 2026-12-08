with duplicate_grain as (
    select itinerary_day_key
    from {{ ref('dim_itinerary_day') }}
    group by itinerary_day_key
    having count(*) > 1
), invalid_keys as (
    select m.itinerary_day_key
    from {{ ref('dim_itinerary_day') }} as m
    left join {{ ref('dim_sailing') }} as d0 on m.sailing_key = d0.sailing_key
    left join {{ ref('dim_date') }} as d1 on m.date_key = d1.date_key
    where m.itinerary_day_key is null
        or m.sailing_key is null
        or m.date_key is null
        or m.day_type is null
        or m.day_number is null
        or (m.sailing_key is not null and d0.sailing_key is null)
        or (m.date_key is not null and d1.date_key is null)
)
select *, 'duplicate_grain' as violation from duplicate_grain
union all
select *, 'null_or_unmatched_key' as violation from invalid_keys

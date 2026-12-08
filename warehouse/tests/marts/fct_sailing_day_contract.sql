with duplicate_grain as (
    select sailing_key, date_key
    from {{ ref('fct_sailing_day') }}
    group by sailing_key, date_key
    having count(*) > 1
), invalid_keys as (
    select m.sailing_key, m.date_key
    from {{ ref('fct_sailing_day') }} as m
    left join {{ ref('dim_sailing') }} as d0 on m.sailing_key = d0.sailing_key
    left join {{ ref('dim_ship') }} as d1 on m.ship_key = d1.ship_key
    left join {{ ref('dim_date') }} as d2 on m.date_key = d2.date_key
    left join {{ ref('dim_itinerary_day') }} as d3 on m.itinerary_day_key = d3.itinerary_day_key
    where m.sailing_key is null
        or m.ship_key is null
        or m.date_key is null
        or m.itinerary_day_key is null
        or m.pcd is null
        or m.apcd is null
        or m.day_type is null
        or (m.sailing_key is not null and d0.sailing_key is null)
        or (m.ship_key is not null and d1.ship_key is null)
        or (m.date_key is not null and d2.date_key is null)
        or (m.itinerary_day_key is not null and d3.itinerary_day_key is null)
)
select *, 'duplicate_grain' as violation from duplicate_grain
union all
select *, 'null_or_unmatched_key' as violation from invalid_keys

with duplicate_grain as (
    select sailing_key
    from {{ ref('dim_sailing') }}
    group by sailing_key
    having count(*) > 1
), invalid_keys as (
    select m.sailing_key
    from {{ ref('dim_sailing') }} as m
    left join {{ ref('dim_ship') }} as d0 on m.ship_key = d0.ship_key
    left join {{ ref('dim_itinerary') }} as d1 on m.itinerary_key = d1.itinerary_key
    left join {{ ref('dim_date') }} as d2 on m.embark_date_key = d2.date_key
    left join {{ ref('dim_date') }} as d3 on m.debark_date_key = d3.date_key
    where m.sailing_key is null
        or m.sailing_id is null
        or m.ship_key is null
        or m.itinerary_key is null
        or m.embark_date_key is null
        or m.debark_date_key is null
        or m.embark_at is null
        or m.debark_at is null
        or (m.ship_key is not null and d0.ship_key is null)
        or (m.itinerary_key is not null and d1.itinerary_key is null)
        or (m.embark_date_key is not null and d2.date_key is null)
        or (m.debark_date_key is not null and d3.date_key is null)
)
select *, 'duplicate_grain' as violation from duplicate_grain
union all
select *, 'null_or_unmatched_key' as violation from invalid_keys

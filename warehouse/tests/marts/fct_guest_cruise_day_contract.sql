with duplicate_grain as (
    select guest_key, sailing_key, date_key
    from {{ ref('fct_guest_cruise_day') }}
    group by guest_key, sailing_key, date_key
    having count(*) > 1
), invalid_keys as (
    select m.guest_key, m.sailing_key, m.date_key
    from {{ ref('fct_guest_cruise_day') }} as m
    left join {{ ref('dim_guest') }} as d0 on m.guest_key = d0.guest_key
    left join {{ ref('dim_sailing') }} as d1 on m.sailing_key = d1.sailing_key
    left join {{ ref('dim_date') }} as d2 on m.date_key = d2.date_key
    left join {{ ref('dim_ship') }} as d3 on m.ship_key = d3.ship_key
    left join {{ ref('dim_guest_version') }} as d4 on m.embark_guest_version_key = d4.guest_version_key
    left join {{ ref('dim_cabin_category') }} as d5 on m.cabin_category_key = d5.cabin_category_key
    left join {{ ref('dim_party_type') }} as d6 on m.party_type_key = d6.party_type_key
    left join {{ ref('dim_channel') }} as d7 on m.channel_key = d7.channel_key
    left join {{ ref('dim_loyalty_tier') }} as d8 on m.embark_loyalty_tier_key = d8.loyalty_tier_key
    where m.guest_key is null
        or m.sailing_key is null
        or m.date_key is null
        or m.ship_key is null
        or m.embark_guest_version_key is null
        or m.cabin_category_key is null
        or m.party_type_key is null
        or m.channel_key is null
        or m.eligible_pcd is null
        or m.embark_loyalty_tier_key is null
        or (m.guest_key is not null and d0.guest_key is null)
        or (m.sailing_key is not null and d1.sailing_key is null)
        or (m.date_key is not null and d2.date_key is null)
        or (m.ship_key is not null and d3.ship_key is null)
        or (m.embark_guest_version_key is not null and d4.guest_version_key is null)
        or (m.cabin_category_key is not null and d5.cabin_category_key is null)
        or (m.party_type_key is not null and d6.party_type_key is null)
        or (m.channel_key is not null and d7.channel_key is null)
        or (m.embark_loyalty_tier_key is not null and d8.loyalty_tier_key is null)
)
select *, 'duplicate_grain' as violation from duplicate_grain
union all
select *, 'null_or_unmatched_key' as violation from invalid_keys

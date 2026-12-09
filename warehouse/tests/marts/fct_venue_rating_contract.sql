with duplicate_grain as (
    select response_id, venue_key
    from {{ ref('fct_venue_rating') }}
    group by response_id, venue_key
    having count(*) > 1
), invalid_keys as (
    select m.response_id, m.venue_key
    from {{ ref('fct_venue_rating') }} as m
    left join {{ ref('dim_venue') }} as d0 on m.venue_key = d0.venue_key
    left join {{ ref('dim_sailing') }} as d1 on m.sailing_key = d1.sailing_key
    left join {{ ref('dim_ship') }} as d2 on m.ship_key = d2.ship_key
    left join {{ ref('dim_issue_type') }} as d3 on m.issue_type_key = d3.issue_type_key
    left join {{ ref('dim_cabin_category') }} as d4 on m.cabin_category_key = d4.cabin_category_key
    left join {{ ref('dim_loyalty_tier') }} as d5 on m.embark_loyalty_tier_key = d5.loyalty_tier_key
    left join {{ ref('dim_party_type') }} as d6 on m.party_type_key = d6.party_type_key
    left join {{ ref('dim_channel') }} as d7 on m.channel_key = d7.channel_key
    left join {{ ref('dim_guest') }} as d8 on m.guest_key = d8.guest_key
    left join {{ ref('dim_guest_version') }} as d9 on m.embark_guest_version_key = d9.guest_version_key
    where m.response_id is null
        or m.venue_key is null
        or m.sailing_key is null
        or m.ship_key is null
        or m.csat is null
        or m.rated_service_date is null
        or m.cabin_category_key is null
        or m.embark_loyalty_tier_key is null
        or m.party_type_key is null
        or m.channel_key is null
        or m.guest_key is null
        or m.embark_guest_version_key is null
        or (m.venue_key is not null and d0.venue_key is null)
        or (m.sailing_key is not null and d1.sailing_key is null)
        or (m.ship_key is not null and d2.ship_key is null)
        or (m.issue_type_key is not null and d3.issue_type_key is null)
        or (m.cabin_category_key is not null and d4.cabin_category_key is null)
        or (m.embark_loyalty_tier_key is not null and d5.loyalty_tier_key is null)
        or (m.party_type_key is not null and d6.party_type_key is null)
        or (m.channel_key is not null and d7.channel_key is null)
        or (m.guest_key is not null and d8.guest_key is null)
        or (m.embark_guest_version_key is not null and d9.guest_version_key is null)
)
select *, 'duplicate_grain' as violation from duplicate_grain
union all
select *, 'null_or_unmatched_key' as violation from invalid_keys

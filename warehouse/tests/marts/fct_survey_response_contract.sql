with duplicate_grain as (
    select response_id
    from {{ ref('fct_survey_response') }}
    group by response_id
    having count(*) > 1
), invalid_keys as (
    select m.response_id
    from {{ ref('fct_survey_response') }} as m
    left join {{ ref('dim_guest') }} as d0 on m.guest_key = d0.guest_key
    left join {{ ref('dim_sailing') }} as d1 on m.sailing_key = d1.sailing_key
    left join {{ ref('dim_ship') }} as d2 on m.ship_key = d2.ship_key
    left join {{ ref('dim_date') }} as d3 on m.received_date_key = d3.date_key
    left join {{ ref('dim_guest_version') }} as d4 on m.embark_guest_version_key = d4.guest_version_key
    left join {{ ref('dim_loyalty_tier') }} as d5 on m.embark_loyalty_tier_key = d5.loyalty_tier_key
    left join {{ ref('dim_cabin_category') }} as d6 on m.cabin_category_key = d6.cabin_category_key
    left join {{ ref('dim_party_type') }} as d7 on m.party_type_key = d7.party_type_key
    left join {{ ref('dim_channel') }} as d8 on m.channel_key = d8.channel_key
    where m.response_id is null
        or m.guest_key is null
        or m.sailing_key is null
        or m.ship_key is null
        or m.received_date_key is null
        or m.received_at is null
        or m.embark_guest_version_key is null
        or m.recommendation_score is null
        or m.overall_csat is null
        or m.embark_loyalty_tier_key is null
        or m.any_issue is null
        or m.issue_count is null
        or m.cabin_category_key is null
        or m.party_type_key is null
        or m.channel_key is null
        or (m.guest_key is not null and d0.guest_key is null)
        or (m.sailing_key is not null and d1.sailing_key is null)
        or (m.ship_key is not null and d2.ship_key is null)
        or (m.received_date_key is not null and d3.date_key is null)
        or (m.embark_guest_version_key is not null and d4.guest_version_key is null)
        or (m.embark_loyalty_tier_key is not null and d5.loyalty_tier_key is null)
        or (m.cabin_category_key is not null and d6.cabin_category_key is null)
        or (m.party_type_key is not null and d7.party_type_key is null)
        or (m.channel_key is not null and d8.channel_key is null)
)
select *, 'duplicate_grain' as violation from duplicate_grain
union all
select *, 'null_or_unmatched_key' as violation from invalid_keys

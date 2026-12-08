{{ config(materialized='table', schema='marts') }}

with issues as (
    select response_id, count(*) filter (where issue_category is not null)::integer as issue_count
    from {{ ref('int_venue_rating_selection') }}
    where selection_state = 'valid'
    group by response_id
)
select s.response_id, s.guest_key, s.sailing_key, s.ship_key,
    to_char({{ utc_date('s.received_at') }}, 'YYYY-MM-DD') as received_date_key,
    s.received_at, s.embark_guest_version_key, s.recommendation_score, s.overall_csat,
    s.embark_loyalty_tier_key, coalesce(i.issue_count, 0) > 0 as any_issue,
    coalesce(i.issue_count, 0) as issue_count, s.cabin_category_key, s.party_type_key, s.channel_key
from {{ ref('int_canonical_survey') }} as s
left join issues as i on s.response_id = i.response_id

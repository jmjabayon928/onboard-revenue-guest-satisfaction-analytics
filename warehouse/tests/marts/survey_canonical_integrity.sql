with response_counts as (
    select guest_key, sailing_key, count(*) as responses
    from {{ ref('fct_survey_response') }} group by guest_key, sailing_key
), issue_counts as (
    select response_id, count(*) filter (where issue_type_key is not null) as issues
    from {{ ref('fct_venue_rating') }} group by response_id
)
select s.response_id, 'response_scope' as violation
from {{ ref('fct_survey_response') }} as s
left join {{ ref('fct_guest_sailing') }} as g using (guest_key, sailing_key)
left join response_counts as n using (guest_key, sailing_key)
left join issue_counts as i using (response_id)
where g.eligible is distinct from true or g.survey_responded is distinct from true
    or n.responses <> 1 or s.recommendation_score not between 0 and 10
    or s.overall_csat not between 1 and 5
    or {{ utc_date('s.received_at') }} > {{ cutoff_date() }}
    or s.ship_key is distinct from g.ship_key
    or s.embark_guest_version_key is distinct from g.embark_guest_version_key
    or s.embark_loyalty_tier_key is distinct from g.embark_loyalty_tier_key
    or s.cabin_category_key is distinct from g.cabin_category_key
    or s.party_type_key is distinct from g.party_type_key
    or s.channel_key is distinct from g.channel_key
    or s.issue_count <> coalesce(i.issues, 0) or s.any_issue <> (coalesce(i.issues, 0) > 0)
union all
select r.response_id, 'rating_scope'
from {{ ref('fct_venue_rating') }} as r
left join {{ ref('fct_survey_response') }} as s using (response_id)
where s.response_id is null or r.csat not between 1 and 5
    or r.guest_key is distinct from s.guest_key or r.sailing_key is distinct from s.sailing_key
    or r.ship_key is distinct from s.ship_key
    or r.embark_guest_version_key is distinct from s.embark_guest_version_key
    or r.embark_loyalty_tier_key is distinct from s.embark_loyalty_tier_key
    or r.cabin_category_key is distinct from s.cabin_category_key
    or r.party_type_key is distinct from s.party_type_key or r.channel_key is distinct from s.channel_key

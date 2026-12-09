{{ config(materialized='table', schema='intermediate') }}

select r.response_id, r.venue_id, r.csat, r.issue_category, r.issue_severity,
    r.rated_service_date, s.guest_key, s.sailing_key, s.ship_key, s.embark_guest_version_key,
    s.embark_loyalty_tier_key, s.cabin_category_key, s.party_type_key, s.channel_key,
    v.venue_key,
    case
        when s.response_id is null then 'noncanonical_response'
        when r.csat not between 1 and 5 then 'invalid_score'
        when r.issue_severity is not null and r.issue_severity not in ('none', 'low', 'medium', 'high')
            then 'invalid_issue'
        when (r.issue_category is null and r.issue_severity in ('low', 'medium', 'high'))
            or (r.issue_category is not null and coalesce(r.issue_severity, 'none') = 'none')
            then 'invalid_issue'
        when d.sailing_id is null or r.rated_service_date < s.eligible_from
            or r.rated_service_date > s.eligible_to_exclusive
            or (r.rated_service_date = s.eligible_to_exclusive and d.day_type <> 'debark')
            then 'invalid_service_date'
        when v.venue_key is null then 'unmatched_venue'
        else 'valid'
    end as selection_state
from {{ ref('stg_venue_ratings') }} as r
left join {{ ref('int_canonical_survey') }} as s on r.response_id = s.response_id
left join {{ ref('stg_itinerary_days') }} as d
    on s.sailing_id = d.sailing_id and r.rated_service_date = d.operational_date
left join {{ ref('dim_venue') }} as v on r.venue_id = v.venue_id and s.ship_key = v.ship_key
    and r.rated_service_date >= v.effective_from
    and (r.rated_service_date < v.effective_to or v.effective_to is null)

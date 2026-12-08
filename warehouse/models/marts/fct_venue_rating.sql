{{ config(materialized='table', schema='marts') }}

select response_id, venue_key, sailing_key, ship_key, csat,
    case when issue_category is not null then {{ analytics_key(['issue_category']) }} end as issue_type_key,
    issue_severity as severity, rated_service_date, cabin_category_key, embark_loyalty_tier_key,
    party_type_key, channel_key, guest_key, embark_guest_version_key
from {{ ref('int_venue_rating_selection') }}
where selection_state = 'valid'

{{ config(materialized='table', schema='marts', indexes=[{'columns': ['sailing_key', 'date_key']}]) }}

select
    g.guest_key, g.sailing_key,
    to_char(d.operational_date, 'YYYY-MM-DD') as date_key,
    g.ship_key, g.embark_guest_version_key, g.cabin_category_key,
    g.party_type_key, g.channel_key, true as eligible_pcd, g.embark_loyalty_tier_key
from {{ ref('int_guest_sailing') }} as g
join {{ ref('stg_itinerary_days') }} as d on g.sailing_id = d.sailing_id
where g.eligible and d.eligible_cruise_day and d.day_type <> 'debark'
    and d.operational_date >= g.eligible_from and d.operational_date < g.eligible_to_exclusive
    and d.operational_date <= {{ cutoff_date() }}

{{ config(materialized='table', schema='intermediate', indexes=[{'columns': ['guest_id', 'sailing_id']}, {'columns': ['guest_key', 'sailing_key']}]) }}

select
    g.guest_id,
    g.sailing_id,
    {{ analytics_key(["g.guest_id"]) }} as guest_key,
    {{ analytics_key(["g.sailing_id"]) }} as sailing_key,
    {{ analytics_key(["s.ship_id"]) }} as ship_key,
    v.guest_version_key as embark_guest_version_key,
    v.loyalty_tier_key as embark_loyalty_tier_key,
    {{ analytics_key(["g.cabin_category"]) }} as cabin_category_key,
    {{ analytics_key(["g.party_type"]) }} as party_type_key,
    {{ analytics_key(["g.booking_channel"]) }} as channel_key,
    g.eligible_from,
    g.eligible_to_exclusive,
    g.booking_status,
    s.embark_at,
    s.debark_at,
    s.embark_date,
    s.debark_date,
    coalesce(g.booking_status = 'sailed' and g.eligible_from <= {{ cutoff_date() }}
        and g.eligible_from < g.eligible_to_exclusive, false) as eligible
from {{ ref('stg_guest_sailings') }} as g
join {{ ref('stg_sailings') }} as s on g.sailing_id = s.sailing_id
left join {{ ref('dim_guest_version') }} as v
    on {{ analytics_key(["g.guest_id"]) }} = v.guest_key
    and s.embark_at >= v.effective_from
    and (s.embark_at < v.effective_to or v.effective_to is null)

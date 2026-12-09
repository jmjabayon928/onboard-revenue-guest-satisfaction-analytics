{{ config(materialized='table', schema='marts', indexes=[{'columns': ['guest_key', 'effective_from']}, {'columns': ['guest_version_key']}]) }}

with history as (
    select
        guest_id, tier, effective_from,
        lead(effective_from) over (
            partition by guest_id order by effective_from, loyalty_event_id
        ) as effective_to
    from {{ ref('stg_guest_loyalty_history') }}
)
select
    {{ analytics_key(["guest_id", "to_char(effective_from at time zone 'UTC', 'YYYY-MM-DD HH24:MI:SS.US')"]) }} as guest_version_key,
    {{ analytics_key(["guest_id"]) }} as guest_key,
    tier as loyalty_tier,
    effective_from,
    effective_to,
    effective_to is null as is_current,
    {{ analytics_key(["tier"]) }} as loyalty_tier_key
from history

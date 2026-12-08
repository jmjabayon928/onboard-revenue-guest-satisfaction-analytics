{{ config(materialized='table', schema='marts', indexes=[{'columns': ['guest_key', 'sailing_key']}]) }}

with spend as (
    select guest_key, sailing_key, sum(net_revenue)::numeric(18,2) as net_revenue,
        bool_or(positive_completed_purchase) as purchaser
    from {{ ref('fct_transaction_line') }}
    group by guest_key, sailing_key
)
select g.guest_key, g.sailing_key, g.ship_key, g.embark_guest_version_key,
    g.cabin_category_key, g.party_type_key, g.channel_key, g.eligible,
    coalesce(t.net_revenue, 0)::numeric(18,2) as net_revenue,
    coalesce(t.purchaser, false) as purchaser,
    g.eligible and s.response_id is not null as survey_responded, g.embark_loyalty_tier_key
from {{ ref('int_guest_sailing') }} as g
left join spend as t on g.guest_key = t.guest_key and g.sailing_key = t.sailing_key
left join {{ ref('int_canonical_survey') }} as s
    on g.guest_key = s.guest_key and g.sailing_key = s.sailing_key

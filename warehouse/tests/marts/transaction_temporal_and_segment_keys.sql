select f.event_id
from {{ ref('fct_transaction_line') }} as f
left join {{ ref('dim_guest_version') }} as v
    on f.transaction_guest_version_key = v.guest_version_key
left join {{ ref('int_guest_sailing') }} as g
    on f.guest_key = g.guest_key and f.sailing_key = g.sailing_key
where v.guest_key is distinct from f.guest_key
    or f.event_at < v.effective_from or (v.effective_to is not null and f.event_at >= v.effective_to)
    or f.ship_key is distinct from g.ship_key or g.eligible is distinct from true
    or f.embark_guest_version_key is distinct from g.embark_guest_version_key
    or f.embark_loyalty_tier_key is distinct from g.embark_loyalty_tier_key
    or f.cabin_category_key is distinct from g.cabin_category_key
    or f.party_type_key is distinct from g.party_type_key
    or f.booking_channel_key is distinct from g.channel_key

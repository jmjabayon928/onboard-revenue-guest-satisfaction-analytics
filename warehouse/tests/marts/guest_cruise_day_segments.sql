select d.guest_key, d.sailing_key, d.date_key
from {{ ref('fct_guest_cruise_day') }} as d
left join {{ ref('int_guest_sailing') }} as g
    on d.guest_key = g.guest_key and d.sailing_key = g.sailing_key
where d.ship_key is distinct from g.ship_key or g.eligible is distinct from true
    or d.embark_guest_version_key is distinct from g.embark_guest_version_key
    or d.embark_loyalty_tier_key is distinct from g.embark_loyalty_tier_key
    or d.cabin_category_key is distinct from g.cabin_category_key
    or d.party_type_key is distinct from g.party_type_key
    or d.channel_key is distinct from g.channel_key

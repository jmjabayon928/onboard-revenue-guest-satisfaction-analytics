select f.event_id
from {{ ref('int_recognized_financial') }} as f
left join {{ ref('int_guest_sailing') }} as g
    on f.guest_id = g.guest_id and f.sailing_id = g.sailing_id
left join {{ ref('stg_itinerary_days') }} as d
    on f.sailing_id = d.sailing_id and f.service_date = d.operational_date
left join {{ ref('stg_products') }} as p
    on f.product_id = p.product_id and f.service_date >= p.effective_from
    and (f.service_date < p.effective_to_exclusive or p.effective_to_exclusive is null)
left join {{ ref('stg_venues') }} as v
    on f.venue_id = v.venue_id and f.service_date >= v.effective_from
    and (f.service_date < v.effective_to_exclusive or v.effective_to_exclusive is null)
left join {{ ref('stg_sailings') }} as s on f.sailing_id = s.sailing_id
where g.eligible is distinct from true or d.sailing_id is null
    or p.product_id is null or v.venue_id is null
    or p.revenue_center is distinct from v.revenue_center
    or (p.venue_id is not null and p.venue_id <> v.venue_id)
    or v.ship_id is distinct from s.ship_id
    or f.service_date < g.eligible_from or f.service_date > g.eligible_to_exclusive
    or (f.service_date = g.eligible_to_exclusive and d.day_type <> 'debark')
    or (p.revenue_center = 'Shore Excursions' and d.day_type <> 'port')
    or (f.service_at at time zone 'UTC'
        + d.local_utc_offset_minutes * interval '1 minute')::date <> f.service_date

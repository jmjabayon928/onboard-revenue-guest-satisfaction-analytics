-- No cutoff or financial recognition filtering in this source-quality gate.
with events as (select * from {{ ref('stg_transactions') }}),
sales as (select * from events where event_type = 'sale' and sale_line_id is not null)
select e.event_id, 'source linkage, units or service date' as reason
from events e
left join {{ ref('stg_sailings') }} s on s.sailing_id = e.sailing_id
left join {{ ref('stg_guest_sailings') }} g
    on g.sailing_id = e.sailing_id and g.guest_id = e.guest_id
left join {{ ref('stg_itinerary_days') }} d
    on d.sailing_id = e.sailing_id and d.operational_date = e.service_date
left join sales o on o.sale_line_id = e.original_sale_line_id
where e.money_unit <> 'dollars' or e.currency <> 'USD'
    or s.sailing_id is null or g.guest_id is null or d.operational_date is null
    or (e.original_sale_line_id is not null and (o.sale_line_id is null
        or (e.guest_id, e.sailing_id, e.product_id, e.venue_id, e.service_date)
            is distinct from (o.guest_id, o.sailing_id, o.product_id, o.venue_id, o.service_date)
        or e.event_at < o.event_at))
    or (select count(*) from {{ ref('stg_products') }} p
        join {{ ref('stg_venues') }} v on v.venue_id = e.venue_id
            and v.ship_id = s.ship_id and v.revenue_center = p.revenue_center
            and v.effective_from <= e.service_date
            and (v.effective_to_exclusive is null or e.service_date < v.effective_to_exclusive)
        where p.product_id = e.product_id and p.effective_from <= e.service_date
            and (p.effective_to_exclusive is null or e.service_date < p.effective_to_exclusive)
            and (p.venue_id is null or p.venue_id = e.venue_id)
            and (p.revenue_center <> 'Shore Excursions' or d.day_type = 'port')) <> 1
union all
select min(event_id), 'ambiguous original sale line'
from sales
group by sale_line_id having count(*) > 1

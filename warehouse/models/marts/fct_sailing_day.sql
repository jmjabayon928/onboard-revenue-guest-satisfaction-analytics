{{ config(materialized='table', schema='marts') }}

with guest_days as (
    select sailing_key, date_key, count(*)::integer as pcd
    from {{ ref('fct_guest_cruise_day') }}
    group by sailing_key, date_key
)
select
    {{ analytics_key(["d.sailing_id"]) }} as sailing_key,
    {{ analytics_key(["s.ship_id"]) }} as ship_key,
    to_char(d.operational_date, 'YYYY-MM-DD') as date_key,
    {{ analytics_key(["d.sailing_id", "d.operational_date"]) }} as itinerary_day_key,
    coalesce(g.pcd, 0) as pcd,
    case when d.eligible_cruise_day and d.day_type <> 'debark'
        and s.status <> 'cancelled' then h.lower_berths else 0 end as apcd,
    d.day_type
from {{ ref('stg_itinerary_days') }} as d
join {{ ref('stg_sailings') }} as s on d.sailing_id = s.sailing_id
join {{ ref('stg_ships') }} as h on s.ship_id = h.ship_id
left join guest_days as g on {{ analytics_key(["d.sailing_id"]) }} = g.sailing_key
    and to_char(d.operational_date, 'YYYY-MM-DD') = g.date_key
where d.operational_date <= {{ cutoff_date() }}

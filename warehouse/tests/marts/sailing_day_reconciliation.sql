with detail as (
    select sailing_key, date_key, count(*)::integer as pcd
    from {{ ref('fct_guest_cruise_day') }} where eligible_pcd group by sailing_key, date_key
), expected as (
    select {{ analytics_key(['d.sailing_id']) }} as sailing_key,
        to_char(d.operational_date, 'YYYY-MM-DD') as date_key,
        case when d.eligible_cruise_day and d.day_type <> 'debark'
            and s.status <> 'cancelled' then h.lower_berths else 0 end as apcd
    from {{ ref('stg_itinerary_days') }} as d
    join {{ ref('stg_sailings') }} as s using (sailing_id)
    join {{ ref('stg_ships') }} as h using (ship_id)
    where d.operational_date <= {{ cutoff_date() }}
)
select sailing_key, date_key
from expected as e
full outer join {{ ref('fct_sailing_day') }} as f using (sailing_key, date_key)
left join detail as d using (sailing_key, date_key)
where e.apcd is distinct from f.apcd or coalesce(d.pcd, 0) is distinct from f.pcd

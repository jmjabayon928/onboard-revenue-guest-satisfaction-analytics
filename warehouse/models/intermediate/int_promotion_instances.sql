{{ config(materialized='table', schema='intermediate', indexes=[{'columns': ['instance_id']}]) }}

select i.*, p.campaign_id,
    {{ analytics_key(["i.promotion_id"]) }} as promotion_key,
    {{ analytics_key(["p.campaign_id"]) }} as campaign_key,
    {{ analytics_key(["i.sailing_id"]) }} as sailing_key, {{ analytics_key(["i.ship_id"]) }} as ship_key,
    s.itinerary_id, s.embark_date,
    d.day_type, d.day_number, d.operational_date, d.local_utc_offset_minutes,
    extract(isodow from d.operational_date)::integer as weekday,
    extract(hour from (i.window_start_at at time zone 'UTC'
        + d.local_utc_offset_minutes * interval '1 minute'))::integer as local_start_hour,
    case when extract(month from d.operational_date) in (6, 7, 8)
        or (extract(month from d.operational_date) = 12 and extract(day from d.operational_date) >= 20)
        or (extract(month from d.operational_date) = 1 and extract(day from d.operational_date) <= 3)
        then 'high' else 'ordinary' end as season_group
from {{ ref('stg_promotion_instances') }} as i
join {{ ref('stg_promotions') }} as p on i.promotion_id = p.promotion_id
join {{ ref('stg_sailings') }} as s on i.sailing_id = s.sailing_id and i.ship_id = s.ship_id
join {{ ref('stg_itinerary_days') }} as d on i.sailing_id = d.sailing_id
    and (i.window_start_at at time zone 'UTC'
        + d.local_utc_offset_minutes * interval '1 minute')::date = d.operational_date
where {{ utc_date('i.evaluation_end_at') }} <= {{ cutoff_date() }}

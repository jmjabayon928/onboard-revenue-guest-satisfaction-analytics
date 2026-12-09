{{ config(materialized='table', schema='intermediate') }}

select i.instance_id, i.sailing_id, i.venue_id,
    'window'::text as component_id, 'window'::text as component_type,
    i.window_start_at as start_at, i.window_end_at as end_at
from {{ ref('int_promotion_instances') }} as i
union all
select i.instance_id, i.sailing_id, i.venue_id, 'adjacent', 'adjacent',
    i.window_end_at, i.evaluation_end_at
from {{ ref('int_promotion_instances') }} as i
where i.promotion_id = 'happy_hour' and i.evaluation_end_at > i.window_end_at
union all
select i.instance_id, i.sailing_id, v.venue_id, 'affected_venue:' || v.venue_id, 'affected_venue',
    i.window_end_at, i.evaluation_end_at
from {{ ref('int_promotion_instances') }} as i
join {{ ref('stg_venues') }} as v on i.ship_id = v.ship_id
    and v.revenue_center = 'Photo' and i.operational_date >= v.effective_from
    and (i.operational_date < v.effective_to_exclusive or v.effective_to_exclusive is null)
where i.promotion_id = 'happy_hour' and i.evaluation_end_at > i.window_end_at

{{ config(materialized='table', schema='intermediate') }}

select
    e.instance_id, e.guest_id, e.sailing_id, g.guest_key,
    i.sailing_key, i.ship_key, i.promotion_key, i.campaign_key,
    e.assignment_unit_id, a.arm, e.eligibility_at, a.assigned_at,
    a.method as assignment_method, i.assignment_unit, i.window_start_at, i.window_end_at
from {{ ref('stg_promotion_eligibility') }} as e
join {{ ref('int_promotion_instances') }} as i on e.instance_id = i.instance_id
left join {{ ref('stg_experiment_assignments') }} as a
    on e.instance_id = a.instance_id and e.assignment_unit_id = a.assignment_unit_id
left join {{ ref('int_guest_sailing') }} as g
    on e.guest_id = g.guest_id and e.sailing_id = g.sailing_id

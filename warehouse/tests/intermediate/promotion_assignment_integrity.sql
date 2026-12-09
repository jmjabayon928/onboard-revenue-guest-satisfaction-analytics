with first_exposures as (
    select instance_id, guest_id, min(event_at) as first_exposure_at
    from {{ ref('stg_campaign_exposures') }}
    where event_type = 'exposure'
    group by instance_id, guest_id
)
select m.instance_id, m.guest_id, 'assignment' as violation
from {{ ref('int_promotion_members') }} as m
join {{ ref('int_promotion_instances') }} as i using (instance_id)
left join {{ ref('int_guest_sailing') }} as g
    on m.guest_id = g.guest_id and m.sailing_id = g.sailing_id
where m.arm is null or m.arm not in ('treatment', 'control')
    or m.assigned_at is null or m.eligibility_at > i.eligibility_cutoff_at
    or m.eligibility_at > m.assigned_at or m.assigned_at >= m.window_start_at
    or m.window_start_at >= m.window_end_at
    or m.sailing_id <> i.sailing_id or g.eligible is distinct from true
    or i.operational_date < g.eligible_from or i.operational_date > g.eligible_to_exclusive
    or m.assignment_method not in ('randomized', 'matched', 'did')
    or (m.assignment_unit = 'guest' and m.assignment_unit_id <> m.guest_id)
    or (m.assignment_unit = 'sailing' and m.assignment_unit_id <> m.sailing_id)
union all
select x.instance_id, x.guest_id, 'exposure_or_engagement'
from {{ ref('stg_campaign_exposures') }} as x
join {{ ref('int_promotion_instances') }} as i using (instance_id)
left join {{ ref('int_promotion_members') }} as m
    on x.instance_id = m.instance_id and x.guest_id = m.guest_id
left join first_exposures as e
    on x.instance_id = e.instance_id and x.guest_id = e.guest_id
where {{ utc_date('x.event_at') }} <= {{ cutoff_date() }} and (
    m.guest_id is null or m.arm <> 'treatment' or x.sailing_id <> m.sailing_id
    or x.event_at <= m.assigned_at or x.event_at >= i.window_end_at
    or (x.event_type = 'exposure' and x.event_at >= i.window_start_at)
    or (x.event_type = 'engagement'
        and (e.first_exposure_at is null or e.first_exposure_at > x.event_at))
)

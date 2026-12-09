{{ config(materialized='table', schema='intermediate', indexes=[{'columns': ['instance_id', 'guest_id']}]) }}

with activity as (
    select x.instance_id, x.guest_id,
        min(x.event_at) filter (where x.event_type = 'exposure') as first_exposure_at,
        max(x.event_at) filter (where x.event_type = 'engagement') as last_engagement_at
    from {{ ref('stg_campaign_exposures') }} as x
    where {{ utc_date('x.event_at') }} <= {{ cutoff_date() }}
    group by x.instance_id, x.guest_id
), redemptions as (
    select r.instance_id, r.guest_id,
        bool_or(f.event_id is not null) as redeemed
    from {{ ref('stg_promotion_redemptions') }} as r
    join {{ ref('int_promotion_instances') }} as i on r.instance_id = i.instance_id
    join activity as a on r.instance_id = a.instance_id and r.guest_id = a.guest_id
        and r.redeemed_at >= a.first_exposure_at
    left join {{ ref('int_recognized_financial') }} as f on r.sale_line_id = f.sale_line_id
        and r.guest_id = f.guest_id and r.sailing_id = f.sailing_id
        and f.venue_id = i.venue_id and f.discount_amount > 0
        and f.gross_sales > f.discount_amount
        and r.redeemed_at >= i.window_start_at and r.redeemed_at < i.window_end_at
        and f.service_at >= i.window_start_at and f.service_at < i.window_end_at
    where {{ utc_date('r.redeemed_at') }} <= {{ cutoff_date() }}
    group by r.instance_id, r.guest_id
), conversions as (
    select distinct m.instance_id, m.guest_id
    from {{ ref('int_promotion_members') }} as m
    join {{ ref('int_promotion_instances') }} as i on m.instance_id = i.instance_id
    join {{ ref('int_recognized_financial') }} as f on m.guest_id = f.guest_id
        and m.sailing_id = f.sailing_id and f.venue_id = i.venue_id
        and f.service_at >= i.window_start_at and f.service_at < i.window_end_at
    where f.event_type = 'sale' and f.gross_sales > f.discount_amount
)
select m.*,
    coalesce(m.arm = 'treatment' and a.first_exposure_at > m.assigned_at
        and a.first_exposure_at < m.window_start_at, false) as exposed,
    coalesce(m.arm = 'treatment' and a.first_exposure_at > m.assigned_at
        and a.first_exposure_at < m.window_start_at
        and a.last_engagement_at >= a.first_exposure_at
        and a.last_engagement_at < m.window_end_at, false) as engaged,
    coalesce(m.arm = 'treatment' and a.first_exposure_at > m.assigned_at
        and a.first_exposure_at < m.window_start_at and r.redeemed, false) as redeemed,
    c.guest_id is not null as converted
from {{ ref('int_promotion_members') }} as m
left join activity as a on m.instance_id = a.instance_id and m.guest_id = a.guest_id
left join redemptions as r on m.instance_id = r.instance_id and m.guest_id = r.guest_id
left join conversions as c on m.instance_id = c.instance_id and m.guest_id = c.guest_id

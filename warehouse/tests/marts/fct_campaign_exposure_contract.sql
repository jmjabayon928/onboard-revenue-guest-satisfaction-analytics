with duplicate_grain as (
    select instance_id, guest_key, sailing_key
    from {{ ref('fct_campaign_exposure') }}
    group by instance_id, guest_key, sailing_key
    having count(*) > 1
), invalid_keys as (
    select m.instance_id, m.guest_key, m.sailing_key
    from {{ ref('fct_campaign_exposure') }} as m
    left join {{ ref('dim_guest') }} as d0 on m.guest_key = d0.guest_key
    left join {{ ref('dim_sailing') }} as d1 on m.sailing_key = d1.sailing_key
    left join {{ ref('dim_ship') }} as d2 on m.ship_key = d2.ship_key
    left join {{ ref('dim_promotion') }} as d3 on m.promotion_key = d3.promotion_key
    left join {{ ref('dim_campaign') }} as d4 on m.campaign_key = d4.campaign_key
    where m.instance_id is null
        or m.guest_key is null
        or m.sailing_key is null
        or m.ship_key is null
        or m.promotion_key is null
        or m.campaign_key is null
        or m.assignment_unit_id is null
        or m.arm is null
        or m.eligibility_at is null
        or m.assigned_at is null
        or m.exposed is null
        or m.engaged is null
        or m.redeemed is null
        or m.converted is null
        or m.window_start_at is null
        or m.window_end_at is null
        or m.assignment_method is null
        or m.assignment_unit is null
        or (m.guest_key is not null and d0.guest_key is null)
        or (m.sailing_key is not null and d1.sailing_key is null)
        or (m.ship_key is not null and d2.ship_key is null)
        or (m.promotion_key is not null and d3.promotion_key is null)
        or (m.campaign_key is not null and d4.campaign_key is null)
)
select *, 'duplicate_grain' as violation from duplicate_grain
union all
select *, 'null_or_unmatched_key' as violation from invalid_keys

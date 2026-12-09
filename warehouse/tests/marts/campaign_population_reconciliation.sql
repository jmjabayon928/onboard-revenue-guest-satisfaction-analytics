with expected as (
    select e.instance_id, {{ analytics_key(['e.guest_id']) }} as guest_key,
        {{ analytics_key(['e.sailing_id']) }} as sailing_key
    from {{ ref('stg_promotion_eligibility') }} as e
    join {{ ref('stg_promotion_instances') }} as i using (instance_id)
    where {{ utc_date('i.evaluation_end_at') }} <= {{ cutoff_date() }}
), actual as (
    select instance_id, guest_key, sailing_key from {{ ref('fct_campaign_exposure') }}
)
(select * from expected except all select * from actual)
union all
(select * from actual except all select * from expected)

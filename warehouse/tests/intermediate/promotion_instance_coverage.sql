select s.instance_id
from {{ ref('stg_promotion_instances') }} as s
left join {{ ref('int_promotion_instances') }} as i using (instance_id)
where {{ utc_date('s.evaluation_end_at') }} <= {{ cutoff_date() }}
    and (i.instance_id is null or i.venue_id is null
        or i.evaluation_start_at <> i.window_start_at
        or i.evaluation_end_at < i.window_end_at
        or i.window_start_at >= i.window_end_at
        or i.promotion_id not in ('happy_hour', 'spa_port', 'retail_timing')
        or i.outcome_definition is distinct from case when i.promotion_id = 'happy_hour' then
            'Valid positive completed purchase in offer venue and window; '
            || 'adjacent Bars and Photo 18-20 are disjoint spillover components'
            else 'Valid positive completed purchase in offer venue and window' end)
union all
select instance_id from {{ ref('int_promotion_instances') }}
group by instance_id having count(*) <> 1

select c.cost_id
from {{ ref('stg_campaign_costs') }} as c
left join {{ ref('stg_promotion_instances') }} as i on c.instance_id = i.instance_id
left join {{ ref('stg_promotions') }} as p on i.promotion_id = p.promotion_id
where c.posting_date <= {{ cutoff_date() }} and (
    c.instance_id is null or i.instance_id is null or c.cost_amount < 0
    or c.currency <> 'USD' or p.campaign_id is distinct from c.campaign_id
    or c.allocation_rule <> 'direct_instance_once'
    or (c.cost_amount > 0 and not exists (
        select 1 from {{ ref('stg_experiment_assignments') }} as a
        where a.instance_id = c.instance_id and a.arm = 'treatment'
    ))
)

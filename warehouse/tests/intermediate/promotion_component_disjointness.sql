select a.instance_id, a.component_id, b.instance_id as overlapping_instance,
    b.component_id as overlapping_component
from {{ ref('int_promotion_components') }} as a
join {{ ref('int_promotion_components') }} as b
    on a.sailing_id = b.sailing_id and a.venue_id = b.venue_id
    and (a.instance_id, a.component_id) < (b.instance_id, b.component_id)
    and a.start_at < b.end_at and b.start_at < a.end_at
union all
select instance_id, component_id, instance_id, component_id
from {{ ref('int_promotion_components') }} where start_at >= end_at

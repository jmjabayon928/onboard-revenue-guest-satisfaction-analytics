with histories as (
    select guest_key, count(*) filter (where is_current) as current_count
    from {{ ref('dim_guest_version') }} group by guest_key
), ordered as (
    select *, lead(effective_from) over (partition by guest_key order by effective_from) as next_from
    from {{ ref('dim_guest_version') }}
)
select g.guest_key, 'missing_or_multiple_current' as violation
from {{ ref('dim_guest') }} as g left join histories as h on g.guest_key = h.guest_key
where h.current_count is distinct from 1
union all
select guest_key, 'invalid_or_overlapping_interval' from ordered
where effective_to is distinct from next_from
    or (effective_to is not null and effective_to <= effective_from)
    or is_current is distinct from (effective_to is null)

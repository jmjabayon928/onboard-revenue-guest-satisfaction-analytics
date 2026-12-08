with expected as (
    select guest_id, sailing_id, count(*) as n
    from {{ ref('stg_guest_sailings') }} group by guest_id, sailing_id
), actual as (
    select guest_id, sailing_id, count(*) as n,
        count(embark_guest_version_key) as matched
    from {{ ref('int_guest_sailing') }} group by guest_id, sailing_id
)
select coalesce(e.guest_id, a.guest_id) as guest_id,
    coalesce(e.sailing_id, a.sailing_id) as sailing_id
from expected as e full outer join actual as a using (guest_id, sailing_id)
where e.n is distinct from 1 or a.n is distinct from 1 or a.matched is distinct from 1

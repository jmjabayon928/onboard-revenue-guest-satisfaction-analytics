-- Independent planned source keys and weights must survive source quality handling.
-- A monthly cent tie-out is insufficient if a planned sailing silently disappears.
with expected as (
    select s.ship_id, s.sailing_id, d.operational_date::date as operational_date,
        count(*) as row_count, min(s.planned_guest_count::integer) as planned_pcd
    from {{ source('raw', 'sailings') }} s
    join {{ source('raw', 'itinerary_days') }} d on d.sailing_id = s.sailing_id
    where d.eligible_cruise_day::boolean and d.day_type <> 'debark'
        and s.planned_guest_count::integer > 0
    group by s.ship_id, s.sailing_id, d.operational_date::date
), actual as (
    select s.ship_id, s.sailing_id, d.operational_date, count(*) as row_count,
        min(s.planned_guest_count) as planned_pcd
    from {{ ref('stg_sailings') }} s
    join {{ ref('stg_itinerary_days') }} d on d.sailing_id = s.sailing_id
    where d.eligible_cruise_day and d.day_type <> 'debark' and s.planned_guest_count > 0
    group by s.ship_id, s.sailing_id, d.operational_date
), booking_counts as (
    select sailing_id, count(*) filter (where booking_status = 'sailed') as actual_guests
    from {{ ref('stg_guest_sailings') }}
    group by sailing_id
)
select coalesce(e.sailing_id, a.sailing_id) as sailing_id,
    coalesce(e.operational_date, a.operational_date) as operational_date,
    'missing, duplicate or altered planned driver' as reason
from expected e full outer join actual a using (ship_id, sailing_id, operational_date)
where e.row_count is distinct from 1 or a.row_count is distinct from 1
    or e.planned_pcd is distinct from a.planned_pcd
union all
select s.sailing_id, s.embark_date, 'reconstructed actual count not corroborated in staging'
from {{ ref('stg_sailings') }} s
join control.quality_evidence q on q.source = 'sailings'
    and q.batch_id = s.batch_id and q.source_row_number = s.source_row_number
    and q.build_id = '{{ var("build_id") }}'::uuid and q.rule_id = 'Q10'
    and q.outcome = 'corrected' and q.included
left join booking_counts b on b.sailing_id = s.sailing_id
where s.actual_guest_count is distinct from b.actual_guests

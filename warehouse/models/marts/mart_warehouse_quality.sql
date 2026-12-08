{{ config(materialized='view', schema='marts') }}

select 'Q2'::text as rule_id, 'financial_lifecycle_violation'::text as measure,
    null::text as ship_key, count(*)::bigint as evidence_count
from {{ ref('int_financial_violations') }}
union all
select 'Q4', 'survey_after_cutoff', ship_key, count(*) from {{ ref('int_survey_selection') }}
where selection_state = 'after_cutoff'
group by ship_key
union all
select 'Q4', 'late_canonical_response', ship_key, count(*) from {{ ref('int_canonical_survey') }}
where received_at > debark_at
group by ship_key
union all
select 'Q5', 'guests_with_multiple_loyalty_versions', null::text, count(*)
from (
    select guest_key from {{ ref('dim_guest_version') }}
    group by guest_key having count(*) > 1
) as changed
union all
select 'Q11', 'unreconciled_budget_keys', ship_key, count(*)
from {{ ref('mart_budget_reconciliation') }}
where source_rows is distinct from 1 or difference_cents is distinct from 0
group by ship_key
union all
select 'Q12', 'unreconciled_financial_events', {{ analytics_key(['s.ship_id']) }}, count(*)
from {{ ref('int_financial_reconciliation') }} as r
join {{ ref('stg_sailings') }} as s on r.sailing_id = s.sailing_id
where r.posting_matches is distinct from true or r.recognition_matches is distinct from true
group by s.ship_id
union all
select 'Q13', 'invalid_loyalty_intervals', null::text, count(*)
from {{ ref('dim_guest_version') }}
where effective_to <= effective_from
union all
select 'Q13', 'missing_or_multiple_current_versions', null::text, count(*)
from (
    select g.guest_key from {{ ref('dim_guest') }} as g
    left join {{ ref('dim_guest_version') }} as v using (guest_key)
    group by g.guest_key having count(*) filter (where v.is_current) <> 1
) as invalid_current

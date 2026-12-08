{{ config(materialized='view', schema='marts') }}

select 'Q2'::text as rule_id, 'financial_lifecycle_violation'::text as measure,
    count(*)::bigint as evidence_count
from {{ ref('int_financial_violations') }}
union all
select 'Q4', 'survey_after_cutoff', count(*) from {{ ref('int_survey_selection') }}
where selection_state = 'after_cutoff'
union all
select 'Q4', 'late_canonical_response', count(*) from {{ ref('int_canonical_survey') }}
where received_at > debark_at
union all
select 'Q5', 'guests_with_multiple_loyalty_versions', count(*)
from (
    select guest_key from {{ ref('dim_guest_version') }}
    group by guest_key having count(*) > 1
) as changed
union all
select 'Q11', 'monthly_budget_source_rows', count(*) from {{ ref('int_budget_monthly_source') }}
union all
select 'Q12', 'unreconciled_financial_events', count(*) from {{ ref('int_financial_reconciliation') }}
where posting_matches is distinct from true or recognition_matches is distinct from true
union all
select 'Q13', 'invalid_loyalty_intervals', count(*) from {{ ref('dim_guest_version') }}
where effective_to <= effective_from

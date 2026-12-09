select *
from {{ ref('int_financial_reconciliation') }}
where posting_matches is distinct from true or recognition_matches is distinct from true
    or expected_service_margin_cents is distinct from actual_service_margin_cents

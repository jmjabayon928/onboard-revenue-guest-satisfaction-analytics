with expected as (
    select {{ analytics_key(['guest_id']) }} as guest_key,
        {{ analytics_key(['sailing_id']) }} as sailing_key,
        sum(expected_service_net_cents) / 100 as net_revenue
    from {{ ref('int_financial_reconciliation') }}
    where expected_recognized group by guest_id, sailing_id
), responses as (
    select guest_key, sailing_key, count(*) as response_count
    from {{ ref('int_canonical_survey') }} group by guest_key, sailing_key
)
select g.guest_key, g.sailing_key
from {{ ref('fct_guest_sailing') }} as g
left join expected as e using (guest_key, sailing_key)
left join responses as r using (guest_key, sailing_key)
where g.net_revenue is distinct from coalesce(e.net_revenue, 0)
    or g.survey_responded is distinct from (g.eligible and coalesce(r.response_count, 0) = 1)
    or (not g.eligible and (g.purchaser or g.net_revenue <> 0 or g.survey_responded))

-- Run after a successful combined dbt build. Read-only evidence queries.
-- These reports use normalized staging and independent reconciliation controls.
-- Every *_difference_cents column must be exactly zero for matched components.

select difference_reason, count(*) as events,
    sum(expected_posting_net_cents) as expected_posting_net_cents,
    sum(actual_posting_net_cents) as actual_posting_net_cents,
    sum(actual_posting_net_cents - expected_posting_net_cents) as posting_difference_cents,
    sum(expected_service_net_cents) as expected_service_net_cents,
    sum(actual_service_net_cents) as actual_service_net_cents,
    sum(actual_service_net_cents - expected_service_net_cents) as service_difference_cents,
    sum(actual_service_tax_cents - expected_service_tax_cents) as tax_difference_cents,
    sum(actual_service_cogs_cents - expected_service_cogs_cents) as cogs_difference_cents,
    sum(actual_service_variable_cents - expected_service_variable_cents) as variable_difference_cents,
    sum(actual_service_margin_cents - expected_service_margin_cents) as margin_difference_cents,
    count(*) filter (where not posting_matches or not recognition_matches) as unmatched_events
from intermediate.int_financial_reconciliation
group by difference_reason order by difference_reason;

select ship_key, service_date_key, posting_date_key,
    sum(net_revenue) as net_revenue, sum(tax_collected) as tax,
    sum(recognized_cogs) as cogs,
    sum(net_revenue - recognized_cogs) as gross_profit,
    sum(net_revenue - recognized_cogs - other_variable_cost) as contribution_margin
from marts.fct_transaction_line
group by ship_key, service_date_key, posting_date_key
order by ship_key, service_date_key, posting_date_key;

select ship_key, sum(pcd) as pcd, sum(apcd) as apcd,
    sum(pcd)::numeric / nullif(sum(apcd), 0) as occupancy
from marts.fct_sailing_day group by ship_key order by ship_key;

select ship_key, date_key, sailing_key, embark_loyalty_tier_key, cabin_category_key,
    party_type_key, channel_key, sum(pcd) as pcd
from marts.mart_bi_pcd_aggregate
group by ship_key, date_key, sailing_key, embark_loyalty_tier_key,
    cabin_category_key, party_type_key, channel_key;

select ship_key, sum(net_revenue) as net_revenue,
    count(*) filter (where eligible) as eligible_guest_sailings,
    count(*) filter (where eligible and purchaser) as purchasers,
    count(*) filter (where eligible and survey_responded) as respondents
from marts.fct_guest_sailing group by ship_key order by ship_key;

select month, ship_key, revenue_center_key, budget_version_key,
    source_rows, expected_cents, allocated_cents, difference_cents, allocation_rows
from marts.mart_budget_reconciliation
order by month, ship_key, revenue_center_key, budget_version_key;

select ship_key, sailing_key, embark_loyalty_tier_key, cabin_category_key,
    party_type_key, channel_key,
    count(*) as responses, count(*) filter (where recommendation_score >= 9) as promoters,
    count(*) filter (where recommendation_score <= 6) as detractors,
    sum(overall_csat) as csat_sum, count(*) filter (where overall_csat >= 4) as top_two,
    count(*) filter (where any_issue) as issue_responses
from marts.fct_survey_response
group by ship_key, sailing_key, embark_loyalty_tier_key, cabin_category_key,
    party_type_key, channel_key;

select ship_key, instance_id, arm, count(*) as eligible,
    count(*) filter (where exposed) as reached,
    count(*) filter (where engaged) as engaged,
    count(*) filter (where redeemed) as redeemed,
    count(*) filter (where converted) as converted
from marts.fct_campaign_exposure group by ship_key, instance_id, arm;

select ship_key, instance_id, component_type,
    sum(observed_net_revenue) as observed_revenue,
    sum(counterfactual_net_revenue) as counterfactual_revenue,
    sum(observed_net_revenue - counterfactual_net_revenue) as incremental_revenue,
    sum(observed_margin) as observed_margin, sum(counterfactual_margin) as counterfactual_margin,
    sum(execution_cost) as execution_cost,
    sum(observed_margin - counterfactual_margin - execution_cost) as incremental_margin
from marts.fct_promotion_evaluation
group by ship_key, instance_id, component_type;

select * from marts.mart_promotion_comparison_status
order by ship_key, sailing_key, instance_id;

select * from marts.mart_warehouse_quality order by rule_id, measure, ship_key;

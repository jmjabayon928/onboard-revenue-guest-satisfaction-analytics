-- Run every statement in a READ ONLY transaction using the certified BI role.
-- Expected: zero exception rows for every exception query. Preserve complete outputs.
BEGIN TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY;
-- Detailed eligible guest-days, including nonspenders, independently match every
-- aggregate key. This establishes all valid additive rollups, including combined
-- segments and cross-month date slices. Null keys are a contract violation.
WITH detail AS (
 SELECT date_key,sailing_key,ship_key,embark_loyalty_tier_key,cabin_category_key,
        party_type_key,channel_key,count(*) AS pcd
 FROM marts.fct_guest_cruise_day WHERE eligible_pcd GROUP BY 1,2,3,4,5,6,7
), agg AS (
 SELECT date_key,sailing_key,ship_key,embark_loyalty_tier_key,cabin_category_key,
        party_type_key,channel_key,sum(pcd) AS pcd,count(*) AS multiplicity
 FROM marts.mart_bi_pcd_aggregate GROUP BY 1,2,3,4,5,6,7
)
SELECT date_key,sailing_key,ship_key,embark_loyalty_tier_key,cabin_category_key,
       party_type_key,channel_key,detail.pcd AS expected,agg.pcd AS actual,multiplicity
FROM detail FULL JOIN agg USING(date_key,sailing_key,ship_key,embark_loyalty_tier_key,
       cabin_category_key,party_type_key,channel_key)
WHERE detail.pcd IS DISTINCT FROM agg.pcd OR multiplicity IS DISTINCT FROM 1;

WITH detail AS (
 SELECT sailing_key,date_key,count(*) AS pcd FROM marts.fct_guest_cruise_day
 WHERE eligible_pcd GROUP BY 1,2
)
SELECT d.sailing_key,d.date_key,d.pcd,coalesce(g.pcd,0) AS expected_pcd,d.apcd,
       CASE WHEN d.day_type='debark' THEN 0 ELSE h.lower_berths END AS expected_apcd
FROM marts.fct_sailing_day d LEFT JOIN detail g USING(sailing_key,date_key)
JOIN marts.dim_ship h USING(ship_key)
WHERE d.pcd IS DISTINCT FROM coalesce(g.pcd,0)
   OR d.apcd IS DISTINCT FROM CASE WHEN d.day_type='debark' THEN 0 ELSE h.lower_berths END;

-- Exact financial signs and published posting/service explanation.
SELECT event_id FROM marts.fct_transaction_line
WHERE net_revenue IS DISTINCT FROM gross_sales-discount_amount-refund_amount+net_adjustment
   OR least(gross_sales,discount_amount,refund_amount)<0;
SELECT * FROM marts.mart_financial_posting_daily
WHERE posting_net_amount-service_net_revenue IS DISTINCT FROM explained_net_difference
   OR posting_tax_amount-service_tax IS DISTINCT FROM explained_tax_difference
   OR posting_cost_basis-service_cogs IS DISTINCT FROM explained_cost_difference
   OR posting_variable_cost-service_variable_cost IS DISTINCT FROM explained_variable_difference;
WITH t AS (
 SELECT sailing_key,service_date_key,sum(net_revenue) AS net,sum(tax_collected) AS tax,
   sum(recognized_cogs) AS cogs,sum(other_variable_cost) AS variable
 FROM marts.fct_transaction_line GROUP BY 1,2
), p AS (
 SELECT sailing_key,service_date_key,sum(service_net_revenue) AS net,sum(service_tax) AS tax,
   sum(service_cogs) AS cogs,sum(service_variable_cost) AS variable
 FROM marts.mart_financial_posting_daily GROUP BY 1,2
)
SELECT sailing_key,service_date_key,t.net,p.net FROM t FULL JOIN p USING(sailing_key,service_date_key)
WHERE coalesce(t.net,0)<>coalesce(p.net,0) OR coalesce(t.tax,0)<>coalesce(p.tax,0)
   OR coalesce(t.cogs,0)<>coalesce(p.cogs,0) OR coalesce(t.variable,0)<>coalesce(p.variable,0);

SELECT * FROM marts.mart_budget_reconciliation
WHERE source_rows IS DISTINCT FROM 1 OR difference_cents IS DISTINCT FROM 0;

-- Final service vintage at accepted cutoff; match every certified risk row.
WITH service AS (
 SELECT ship_key,date_trunc('month',service_date_key::date)::date AS month,
        sum(net_revenue) AS final_revenue
 FROM marts.fct_transaction_line GROUP BY 1,2
), reconstructed AS (
 SELECT ship_key,month,sum(net_revenue) AS reconstructed_revenue
 FROM marts.mart_financial_recognition_vintage GROUP BY 1,2
)
SELECT ship_key,month,coalesce(final_revenue,0) AS final_revenue,
       coalesce(reconstructed_revenue,0) AS reconstructed_revenue,
       coalesce(final_revenue,0)-coalesce(reconstructed_revenue,0) AS difference
FROM service FULL JOIN reconstructed USING(ship_key,month) ORDER BY 1,2;

-- Campaign population checks; one row per eligible guest-instance-sailing.
SELECT instance_id,guest_key,sailing_key,count(*) FROM marts.fct_campaign_exposure
GROUP BY 1,2,3 HAVING count(*)<>1;
SELECT ship_key,promotion_key,campaign_key,arm,count(*) AS eligible,
       count(*) FILTER (WHERE exposed) AS reached,
       count(*) FILTER (WHERE exposed AND engaged) AS engaged,
       count(*) FILTER (WHERE exposed AND redeemed) AS redeemed,
       count(*) FILTER (WHERE converted) AS converted
FROM marts.fct_campaign_exposure GROUP BY 1,2,3,4 ORDER BY 1,2,3,4;
-- Independent observed treatment/comparison support, not a recomputed estimate.
SELECT ship_key,promotion_key,campaign_key,component_type,arm,
       count(DISTINCT sailing_key) AS sailings,count(DISTINCT instance_id) AS instances,
       sum(eligible_guests) AS eligible_guests,
       count(*) FILTER (WHERE NOT window_attribution_complete) AS incomplete_units
FROM marts.mart_promotion_assignment_observations GROUP BY 1,2,3,4,5 ORDER BY 1,2,3,4,5;

SELECT o.ship_key,count(DISTINCT o.sailing_key) AS sailings,count(*) AS operation_records,
       sum(o.available_capacity) AS available_capacity,sum(o.planned_capacity) AS planned_capacity,
       sum(o.reservations_requested) AS reservations_requested,
       sum(o.reservations_fulfilled) AS reservations_fulfilled,sum(o.lost_reservations) AS lost_reservations
FROM marts.mart_venue_operations o JOIN marts.dim_venue v USING(venue_key)
JOIN marts.dim_revenue_center c USING(revenue_center_key)
JOIN marts.fct_sailing_day d ON d.sailing_key=o.sailing_key AND d.date_key=o.date_key
WHERE c.revenue_center='Spa' AND d.day_type='port'
GROUP BY 1 ORDER BY 1;
ROLLBACK;

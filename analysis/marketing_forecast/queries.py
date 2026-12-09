"""Only published, read-only warehouse relations are used."""

FUNNEL = """
select e.*, l.campaign_channel
from marts.fct_campaign_exposure e
join marts.mart_promotion_labels l using (promotion_key, campaign_key)
"""
OBSERVATIONS = "select * from marts.mart_promotion_assignment_observations"
COMPONENTS = "select * from marts.fct_promotion_evaluation"
STATUS = "select * from marts.mart_promotion_comparison_status"
LABELS = """
select p.promotion_key, p.promotion_id, l.offer_name, l.campaign_channel
from marts.dim_promotion p join marts.mart_promotion_labels l using (promotion_key)
"""
# Restrict to fully observed calendar months at the fleet boundaries. PCD is
# aggregated independently of financial events, avoiding fact-to-fact fanout.
DAYS = """
with bounds as (
    select min(date_key::date) lo, max(date_key::date) hi from marts.fct_sailing_day
), monthly as (
    select ship_key, date_trunc('month', date_key::date)::date month,
           sum(pcd) pcd, sum(apcd) apcd
    from marts.fct_sailing_day
    group by 1, 2
)
select m.* from monthly m cross join bounds b
where m.month >= b.lo and m.month + interval '1 month' - interval '1 day' <= b.hi
order by ship_key, month
"""
EVENTS = """
select ship_key, date_trunc('month', service_date_key::date)::date month,
       date_trunc('month', greatest(
           posting_date_key::date, (event_at at time zone 'UTC')::date
       ))::date available_month, sum(net_revenue)::numeric(18,2) net_revenue
from marts.fct_transaction_line
group by 1, 2, 3
order by ship_key, month, available_month
"""

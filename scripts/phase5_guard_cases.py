"""Negative native contexts for direct helper filters and invalid role crossings."""
import argparse
from pathlib import Path

from phase5_analytical_cases import row_query
from phase5_oracle import write_expected

# Every case here is independently disallowed by the frozen interface; do not
# adapt expectations to the implementation. Tests need no warehouse mutation.
CASES = [
    ('hidden_purchase_flag','net_revenue','fct_transaction_line',{'positive_completed_purchase':[True]}),
    ('hidden_guest_eligibility','penetration','fct_guest_sailing',{'eligible':[True]}),
    ('hidden_pcd_value','pcd','mart_bi_pcd_aggregate',{'pcd':[0]}),
    ('hidden_campaign_arm','conversion_rate','fct_campaign_exposure',{'arm':['treatment']}),
    ('hidden_budget_key','budget_amount','dim_budget_version',{'budget_version_key':['__absent__']}),
    ('purchase_role_finance','net_revenue','dim_purchase_date',{'date_key':['2025-08-01']}),
    ('posting_role_finance','net_revenue','dim_posting_date',{'date_key':['2025-08-01']}),
    ('received_role_survey','nps','dim_received_date',{'date_key':['2025-08-01']}),
    ('service_role_survey','survey_response_rate','dim_date',{'date_key':['2025-08-01']}),
    ('rated_role_survey','csat_avg','dim_rated_service_date',{'date_key':['2025-08-01']}),
    ('transaction_tier_yield','revenue_per_pcd','dim_transaction_loyalty_tier',{'loyalty_tier_key':['__absent__']}),
    ('product_pcd','pcd','dim_product',{'product_key':['__absent__']}),
    ('segment_apcd','apcd','dim_cabin_category',{'cabin_category_key':['__absent__']}),
    ('analytical_metadata_guard','net_revenue','_ImportMetadata',{'environment':['release-full']}),
]


def generate(out):
    out.mkdir(parents=True,exist_ok=False)
    records=[]
    for case,metric,table,filters in CASES:
        records.append({'case_id':case,'metric_id':metric,'kind':'number','is_blank':'true','value':'','status':'expected'})
        (out/(case+'.dax')).write_text(row_query(case,metric,filters,table,'number'),encoding='utf-8')
    write_expected(out,records)
    return len(records)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('output',type=Path)
    print(generate(p.parse_args().output),'guard expectations; native pending')

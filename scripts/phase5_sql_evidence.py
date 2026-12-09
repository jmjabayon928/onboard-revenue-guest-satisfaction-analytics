"""Reconcile certified descriptive exports to independently aggregated SQL populations."""
import argparse
import json
from pathlib import Path
from decimal import Decimal

from phase5_analytical_cases import load_import
from phase5_validate_import import require


def reconcile(conn, data):
    def rows(sql):
        with conn.cursor() as cur:
            cur.execute(sql)
            cols=[d.name for d in cur.description]
            return [dict(zip(cols,r,strict=True)) for r in cur.fetchall()]
    def exact(expected,actual,keys,values):
        def index(items):
            result={}
            for r in items:
                k=tuple(str(r[x])[:7] if x=='month' else str(r[x]) for x in keys)
                require(k not in result,f'duplicate evidence key {k}')
                result[k]=tuple(Decimal(str(r[x])) for x in values)
            return result
        e,a=index(expected),index(actual)
        require(e==a,f'SQL/export exact reconciliation failure: {keys}, {values}')
        return len(e)
    vintage=rows('''WITH f AS (
      SELECT ship_key,left(service_date_key,7) AS month,sum(net_revenue) AS final_revenue
      FROM marts.fct_transaction_line GROUP BY 1,2), v AS (
      SELECT ship_key,to_char(month,'YYYY-MM') AS month,sum(net_revenue) AS reconstructed_revenue
      FROM marts.mart_financial_recognition_vintage GROUP BY 1,2)
      SELECT ship_key,month,coalesce(final_revenue,0) AS final_revenue,
        coalesce(reconstructed_revenue,0) AS reconstructed_revenue,
        coalesce(final_revenue,0)-coalesce(reconstructed_revenue,0) AS difference
      FROM f FULL JOIN v USING(ship_key,month)''')
    funnel=rows('''SELECT ship_key,promotion_key,campaign_key,arm,count(*) AS eligible_assigned,
      count(*) FILTER (WHERE exposed) AS exposed,count(*) FILTER (WHERE exposed AND engaged) AS engaged,
      count(*) FILTER (WHERE exposed AND redeemed) AS redeemed,count(*) FILTER (WHERE converted) AS converted
      FROM marts.fct_campaign_exposure GROUP BY 1,2,3,4''')
    spa=rows('''SELECT o.ship_key,count(DISTINCT o.sailing_key) AS sailings,count(*) AS operation_records,
      sum(o.available_capacity) AS available_capacity,sum(o.planned_capacity) AS planned_capacity,
      sum(o.reservations_requested) AS reservations_requested,sum(o.reservations_fulfilled) AS reservations_fulfilled,
      sum(o.lost_reservations) AS lost_reservations FROM marts.mart_venue_operations o
      JOIN marts.dim_venue v USING(venue_key) JOIN marts.dim_revenue_center c USING(revenue_center_key)
      JOIN marts.fct_sailing_day d ON d.sailing_key=o.sailing_key AND d.date_key=o.date_key
      WHERE c.revenue_center='Spa' AND d.day_type='port' GROUP BY 1''')
    return {'forecast_vintage_risk':exact(data['forecast_vintage_risk'],vintage,('ship_key','month'),
        ('final_revenue','reconstructed_revenue','difference')),
        'promotion_campaign_funnel':exact(data['promotion_campaign_funnel'],funnel,
            ('ship_key','promotion_key','campaign_key','arm'),('eligible_assigned','exposed','engaged','redeemed','converted')),
        'promotion_spa_capacity':exact(data['promotion_spa_capacity'],spa,('ship_key',),('sailings','operation_records',
            'available_capacity','planned_capacity','reservations_requested','reservations_fulfilled','lost_reservations'))}


def main():
    import psycopg
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('validated_import',type=Path)
    p.add_argument('report',type=Path)
    a=p.parse_args()
    with psycopg.connect('host=localhost port=55433 dbname=aurelia_release_full user=aurelia_bi') as conn:
        conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        require(conn.execute('SELECT current_database(),current_user').fetchone()==('aurelia_release_full','aurelia_bi'),'wrong environment')
        result=reconcile(conn,load_import(a.validated_import))
    a.report.write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(result)


if __name__=='__main__':
    main()

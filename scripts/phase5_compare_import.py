"""Compare native raw analytical table exports against accepted JSON, not charts."""
import argparse
from collections import defaultdict
import csv
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path

from phase5_analytical_cases import load_import
from phase5_compare import compare_value, blank
from phase5_validate_import import require, parse, SCHEMA

# Exact monetary and integer fields in descriptive warehouse reconciliations.
# All statistical estimands and forecast scenario values retain unrounded tolerance.
COUNT_FIELDS = {'row_count','observed_count','sailing_count','ship_count','guest_count',
    'operational_day_rows','missing_count','exception_count','affected_count','sample_size',
    'covered_days','invalid_days','eligible_guest_sailings','eligible_assigned','exposed','engaged',
    'redeemed','converted','pcd','apcd','expected_pcd','actual_pcd','horizon','training_months',
    'calibration_n','n','treatment_sailings','control_sailings','independent_clusters',
    'treated_eligible_assignments','control_eligible_assignments','measurement_rows','covered_rows',
    'supported_treatment_instances','unsupported_treatment_instances','planned_capacity',
    'available_capacity','reservations_requested','reservations_fulfilled','lost_reservations',
    'eligible_preperiod_rows','eligible_preperiod_covered_rows','structurally_unavailable_rows',
    'unexpected_incomplete_rows','placebo_population_mismatch_instances'}
NUMERIC_TEXT = {'numerator','denominator','point_estimate','ci_lower','ci_upper','variance_usd',
    'missing_fraction','observed','expected','difference','observed_net_revenue','counterfactual_net_revenue',
    'observed_margin','counterfactual_margin','execution_cost','posted_scope_cost','posted_execution_cost',
    'incremental_revenue','incremental_margin','roi','revenue_uplift_rate','revenue_lower','revenue_upper',
    'margin_lower','margin_upper','roi_lower','roi_upper','counterfactual','estimate','lower','upper',
    'net_revenue','final_revenue','reconstructed_revenue','forecast_revenue','actual_revenue',
    'revenue_per_pcd','forecast_yield','occupancy','mae','rmse','wape','mase','bias','mape','actual_abs_sum'}


def number(v):
    try:
        d=Decimal(str(v))
        return d if d.is_finite() else None
    except (InvalidOperation,ValueError):
        return None


def classify(name,col,observed):
    if col in COUNT_FIELDS:
        return 'count'
    if name=='n01_reconciliation' and col in ('observed','expected','difference'):
        return 'money'
    if name=='forecast_backtesting' and col=='actual_revenue':
        return 'money'
    if name=='forecast_vintage_risk' and col in ('final_revenue','reconstructed_revenue','difference'):
        return 'money'
    if name=='forecast_history' and col=='net_revenue':
        return 'money'
    if col in NUMERIC_TEXT or 'int' in observed.split(', ') or 'float' in observed.split(', '):
        return 'number'
    if observed=='bool':
        return 'bool'
    return 'text'


def partition(name,rows,columns,kinds,actual=False):
    """Partition on exact categorical values, blank pattern, exact money/counts;
    compare sorted numeric vectors inside each partition. No row-order dependency."""
    groups=defaultdict(list)
    for row in rows:
        exact=[]
        approx=[]
        for c in columns:
            value=row[c]
            is_blank=blank(row['__blank_'+c]) if actual else value is None
            if is_blank:
                require(not actual or value=='',f'blank flag conflicts with value: {c}')
                exact.append((c,None))
                continue
            k=kinds[c]
            if name.startswith('n01_') or name.startswith('n03_'):
                if c=='point_estimate' and row.get('unit')=='USD' and name in ('n01_commercial','n01_segments','n01_dining_revenue'):
                    k='money'
                if c=='point_estimate' and row.get('unit') in ('guest-days','berth-days','slots','reservations','events'):
                    k='count'
                if c=='variance_usd' and name in ('n01_budget','n01_dining_budget'):
                    k='money'
            if k=='bool':
                v=str(value).lower()
                require(v in ('true','false'),f'invalid bool {c}')
                exact.append((c,v))
                continue
            if k in ('count','money','number'):
                d=number(value)
                # Some approved diagnostic columns contain textual values as well.
                if d is None and name!='n01_reconciliation' and c in ('observed','expected','difference'):
                    exact.append((c,str(value)))
                    continue
                require(d is not None,f'invalid numeric {c}: {value}')
                if k=='count':
                    require(d==d.to_integral_value(),f'fractional count {c}')
                if k=='money':
                    require(d==d.quantize(Decimal('.01')),f'fractional cent {c}')
                if k=='number':
                    approx.append(d)
                    exact.append((c,'<numeric>'))
                else:
                    exact.append((c,d))
            else:
                exact.append((c,str(value)))
        groups[tuple(exact)].append(tuple(approx))
    return groups


def compare_table(name,expected,actual,spec):
    columns=list(spec['columns'])
    kinds={c:classify(name,c,t) for c,t in spec['columns'].items()}
    e=partition(name,expected,columns,kinds)
    a=partition(name,actual,columns,kinds,True)
    require(e.keys()==a.keys(),f'{name}: categorical/null/exact value mismatch')
    for key,values in e.items():
        ev,av=sorted(values),sorted(a[key])
        require(len(ev)==len(av),f'{name}: row multiplicity')
        for x,y in zip(ev,av,strict=True):
            require(all(compare_value('number',False,str(i),False,str(j)) for i,j in zip(x,y,strict=True)),
                    f'{name}: numeric tolerance mismatch')
    return len(expected)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('validated_import',type=Path)
    p.add_argument('native_exports',type=Path)
    p.add_argument('report',type=Path)
    args=p.parse_args()
    data=load_import(args.validated_import)
    schema=parse(SCHEMA.read_bytes())
    results={}
    for name,spec in schema['exports'].items():
        try:
            with (args.native_exports/f'a_{name}.csv').open(encoding='utf-8-sig',newline='') as f:
                r=csv.DictReader(f)
                fields=[x.strip('[]') for x in r.fieldnames or []]
                require(len(fields)==len(set(fields)) and set(fields)==set(spec['columns'])|{'__blank_'+c for c in spec['columns']},'column mismatch')
                rows=[{k.strip('[]'):v for k,v in row.items()} for row in r]
            n=compare_table(name,data[name],rows,spec)
            results[name]={'status':'pass','rows':n}
        except (ValueError,KeyError,OSError,TypeError) as exc:
            results[name]={'status':'fail','error':str(exc)}
    args.report.write_text(json.dumps(results,indent=2),encoding='utf-8')
    n=sum(v['status']=='pass' for v in results.values())
    print(f'{n}/43 analytical tables matched')
    raise SystemExit(0 if n==43 else 1)


if __name__=='__main__':
    main()

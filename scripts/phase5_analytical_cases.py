"""Certified JSON oracle and DAX query files; never refit an accepted estimate."""
import argparse
from decimal import Decimal
import json
from pathlib import Path

from phase5_oracle import dax_string, write_expected
from phase5_validate_import import digest, parse, require, SCHEMA


def load_import(root):
    schema=parse(SCHEMA.read_bytes())
    manifest=parse((root/'import_manifest.json').read_bytes())
    require(manifest['status']=='validated' and manifest['identity']==schema['identity']
            and manifest['package_sha256']==schema['package_sha256'],'unaccepted import')
    require(set(manifest['exports'])==set(schema['exports']),'export inventory mismatch')
    result={}
    for name,spec in schema['exports'].items():
        m=manifest['exports'][name]
        require(m['file']==name+'.json','unexpected file name')
        raw=(root/m['file']).read_bytes()
        require(digest(raw)==m['sha256']==spec['sha256'],'import hash mismatch')
        obj=parse(raw)
        require(obj['identity']==manifest['identity'] and obj['columns']==list(spec['columns'])
                and len(obj['rows'])==spec['row_count'],'import schema mismatch')
        result[name]=obj['rows']
    return result


def dax_literal(v):
    if v is None:
        return 'BLANK()'
    if type(v) is bool:
        return 'TRUE()' if v else 'FALSE()'
    if isinstance(v, (int, float, Decimal)):
        return str(v)
    return dax_string(v)


def filter_expression(table,selectors):
    filters=[]
    for col,values in selectors.items():
        args=','.join(dax_literal(v) for v in values)
        filters.append(f"TREATAS({{{args}}}, '{table}'[{col}])")
    return ', '.join(filters)


def row_query(case,measure,selectors,table,kind,ship_keys=None,extra=None):
    expressions=[filter_expression(table,selectors)]
    if ship_keys is not None:
        expressions.append(filter_expression('dim_ship',{'ship_key':ship_keys}))
    for target, values in (extra or {}).items():
        expressions.append(filter_expression(target,values))
    filters=', '.join(x for x in expressions if x)
    value=f"'_Measures'[{measure}]"
    if filters:
        value=f'CALCULATE({value}, {filters})'
    fmt='0.0000' if kind=='money' else '0.################' if kind=='count' else '0.000000000000000E+00'
    output=value if kind=='text' else f'FORMAT({value}, "{fmt}", "en-US")'
    return (f'EVALUATE ROW("case_id", {dax_string(case)}, "metric_id", "{measure}", '
            f'"is_blank", ISBLANK({value}), "value", IF(ISBLANK({value}), "", {output}))\n')


def cannibalisation_value(full, displacement):
    """Signed disjoint measured displacement; no evidence is not measured zero."""
    applicable = [r for r in displacement if r['status'] != 'not_applicable']
    if (full['status'] != 'supported' or len(displacement) != 2 or
            {r['component_type'] for r in displacement} != {'adjacent','affected_venue'} or
            not applicable or any(r['status'] != 'supported' or r['counterfactual_net_revenue'] is None
                                  or r['observed_net_revenue'] is None for r in applicable)):
        return None
    return sum((Decimal(str(r['counterfactual_net_revenue']))-Decimal(str(r['observed_net_revenue']))
                for r in applicable), Decimal(0))


def run(root,out):
    data=load_import(root)
    out.mkdir(parents=True,exist_ok=False)
    expected=[]
    matrix=[]
    ships=sorted(r['ship_key'] for r in data['n01_coverage'] if r['ship_key'] is not None)
    require(len(ships)==2 and len(set(ships))==2, 'invalid fleet scope')
    def add(case,measure,table,selectors,value,kind='number',reason='certified exact row',ship_keys=None,extra=None):
        if ship_keys is None:
            chosen=selectors.get('ship_key',[])
            ship_keys=chosen if len(chosen)==1 and chosen[0] is not None else ships
        expected.append({'case_id':case,'metric_id':measure,'kind':kind,'is_blank':str(value is None).lower(),
                         'value':'' if value is None else str(value),'status':'expected'})
        matrix.append({'case_id':case,'metric_id':measure,'table':table,'selectors':selectors,'ship_keys':ship_keys,'extra':extra or {},'reason':reason})
        (out/f'{case}.dax').write_text(row_query(case,measure,selectors,table,kind,ship_keys,extra),encoding='utf-8')
    def selectors(row,keys):
        return {k:[row[k]] for k in keys}
    for i,row in enumerate(data['n01_cross_sell']):
        add(f'cross_sell_{i}','cross_sell_rate','a_n01_cross_sell',selectors(row,['ship_key','first_center','second_center']),row['point_estimate'])
    for i,row in enumerate(data['promotion_evaluation']):
        keys=selectors(row,['scope_level','ship_key','promotion_key','campaign_key','component_type'])
        component=row['component_type']
        if component=='window':
            add(f'promotion_uplift_{i}','promotion_window_uplift_pct','a_promotion_evaluation',keys,row['revenue_uplift_rate'])
        if component=='full_scope':
            for metric,col in [('incremental_net_revenue','incremental_revenue'),('incremental_contribution_margin','incremental_margin'),('campaign_roi','roi')]:
                # Estimates, even when displayed in USD, use numerical tolerance.
                add(f'{metric}_{i}',metric,'a_promotion_evaluation',keys,row[col])
            adjacent=[r for r in data['promotion_evaluation'] if all(r[k]==row[k] for k in ('scope_level','ship_key','promotion_key','campaign_key')) and r['component_type'] in ('adjacent','affected_venue')]
            cannibal=cannibalisation_value(row,adjacent)
            add(f'cannibalisation_{i}','cannibalisation','a_promotion_evaluation',
                {k:v for k,v in keys.items() if k!='component_type'},cannibal,
                reason='signed disjoint applicable components; all-not-applicable BLANK')
    for i,row in enumerate(data['forecast_next_quarter']):
        keys=selectors(row,['ship_key','month'])
        for metric,col in [('forecast_revenue','forecast_revenue'),('forecast_lower','lower'),('forecast_upper','upper')]:
            add(f'{metric}_{i}',metric,'a_forecast_next_quarter',keys,row[col])
    for month in sorted({r['month'] for r in data['forecast_next_quarter']}):
        rows=[r for r in data['forecast_next_quarter'] if r['month']==month]
        for metric,col in [('forecast_revenue','forecast_revenue'),('forecast_lower','lower'),('forecast_upper','upper')]:
            val=sum(Decimal(str(r[col])) for r in rows) if metric=='forecast_revenue' else None
            add(f'{metric}_fleet_{month}',metric,'a_forecast_next_quarter',{'month':[month]},val,reason='additive point only; never sum bands')
    # Explicit incompatible ship selection and unsupported external dimensions.
    sample=next(r for r in data['n01_cross_sell'] if r['ship_key'] is not None)
    k=selectors(sample,['ship_key','first_center','second_center'])
    add('cross_sell_incompatible_ship','cross_sell_rate','a_n01_cross_sell',k,None,
        ship_keys=[x for x in ships if x!=sample['ship_key']])
    add('cross_sell_fleet_ship_row','cross_sell_rate','a_n01_cross_sell',k,None,ship_keys=ships)
    add('cross_sell_ambiguous','cross_sell_rate','a_n01_cross_sell',{'ship_key':[None]},None)
    add('cross_sell_no_row','cross_sell_rate','a_n01_cross_sell',{'first_center':['__absent__']},None)
    add('cross_sell_unsupported_date','cross_sell_rate','a_n01_cross_sell',k,None,
        extra={'dim_date':{'date_key':['2025-01-01']}})
    forecast=next(iter(data['forecast_next_quarter']))
    add('forecast_band_fleet_with_local_ship','forecast_lower','a_forecast_next_quarter',
        selectors(forecast,['ship_key','month']),None,ship_keys=ships,
        reason='fleet context cannot become ship-only interval via disconnected filter')
    # Partial disconnected local ship/month scope cannot represent a complete fleet.
    add('forecast_incomplete_fleet_ship_month','forecast_revenue','a_forecast_next_quarter',
        selectors(forecast,['ship_key','month']),None,ship_keys=ships)
    for metric in ('forecast_lower','forecast_upper'):
        add(metric+'_ship_multiple_months',metric,'a_forecast_next_quarter',
            {'ship_key':[forecast['ship_key']]},None,ship_keys=[forecast['ship_key']])
    add('forecast_complete_quarter','forecast_revenue','a_forecast_next_quarter',{},
        sum(Decimal(str(r['forecast_revenue'])) for r in data['forecast_next_quarter']),ship_keys=ships)
    for metric,col in [('forecast_revenue','forecast_revenue'),('forecast_lower','lower'),('forecast_upper','upper')]:
        add(metric+'_invalid_raw_filter',metric,'a_forecast_next_quarter',
            {**selectors(forecast,['ship_key','month']),col:[Decimal(str(forecast[col]))]},None)
    # Preserve the original no-promotion-selector cases as ambiguous after integration.
    for metric in ('incremental_conversion','incremental_conversion_count'):
        add(metric+'_blocked',metric,'a_promotion_evaluation',{},None,reason='ambiguous promotion/campaign without unique aggregate selector')
    write_expected(out,expected)
    (out/'analytical_matrix.json').write_text(json.dumps({'cases':matrix,'blocked':['M01/M02 unique accepted aggregates are independently verified by phase5_conversion_cases.py.','Cannibalisation all-not-applicable must be BLANK.','Forecast band requires exactly one selected ship dimension.']},indent=2,default=str),encoding='utf-8')
    print(f'{len(expected)} expected analytical cases; no native DAX executed')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('validated_import',type=Path)
    p.add_argument('output',type=Path)
    a=p.parse_args()
    run(a.validated_import,a.output)


if __name__=='__main__':
    main()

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


def filter_expression(table,selectors):
    filters=[]
    for col,values in selectors.items():
        args=','.join('BLANK()' if v is None else dax_string(v) for v in values)
        filters.append(f"TREATAS({{{args}}}, '{table}'[{col}])")
    return ', '.join(filters)


def row_query(case,measure,selectors,table,kind):
    filters=filter_expression(table,selectors)
    value=f"'_Measures'[{measure}]"
    if filters:
        value=f'CALCULATE({value}, {filters})'
    fmt='0.0000' if kind=='money' else '0.################' if kind=='count' else '0.000000000000000E+00'
    output=value if kind=='text' else f'FORMAT({value}, "{fmt}", "en-US")'
    return (f'EVALUATE ROW("case_id", {dax_string(case)}, "metric_id", "{measure}", '
            f'"is_blank", ISBLANK({value}), "value", IF(ISBLANK({value}), "", {output}))\n')


def run(root,out):
    data=load_import(root)
    out.mkdir(parents=True,exist_ok=False)
    expected=[]
    matrix=[]
    def add(case,measure,table,selectors,value,kind='number',reason='certified exact row'):
        expected.append({'case_id':case,'metric_id':measure,'kind':kind,'is_blank':str(value is None).lower(),
                         'value':'' if value is None else str(value),'status':'expected'})
        matrix.append({'case_id':case,'metric_id':measure,'table':table,'selectors':selectors,'reason':reason})
        (out/f'{case}.dax').write_text(row_query(case,measure,selectors,table,kind),encoding='utf-8')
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
            applicable=[r for r in adjacent if r['status']!='not_applicable']
            if applicable and all(r['incremental_revenue'] is not None for r in applicable):
                cannibal=-sum(Decimal(r['incremental_revenue']) for r in applicable)
            else:
                # No comparable displaced scope is not evidence of measured zero.
                cannibal=None
            add(f'cannibalisation_{i}','cannibalisation','a_promotion_evaluation',keys,cannibal,reason='signed adjacent/affected components; confirm selector with Agent 5.1')
    for i,row in enumerate(data['forecast_next_quarter']):
        keys=selectors(row,['ship_key','month'])
        for metric,col in [('forecast_revenue','forecast_revenue'),('forecast_lower','lower'),('forecast_upper','upper')]:
            add(f'{metric}_{i}',metric,'a_forecast_next_quarter',keys,row[col])
    for month in sorted({r['month'] for r in data['forecast_next_quarter']}):
        rows=[r for r in data['forecast_next_quarter'] if r['month']==month]
        for metric,col in [('forecast_revenue','forecast_revenue'),('forecast_lower','lower'),('forecast_upper','upper')]:
            val=sum(Decimal(str(r[col])) for r in rows) if metric=='forecast_revenue' else None
            add(f'{metric}_fleet_{month}',metric,'a_forecast_next_quarter',{'month':[month]},val,reason='additive point only; never sum bands')
    # Dependency-blocked metrics remain explicitly blank until a matched conversion outcome exists.
    for metric in ('incremental_conversion','incremental_conversion_count'):
        add(metric+'_blocked',metric,'a_promotion_evaluation',{},None,reason='no certified matched conversion counterfactual')
    write_expected(out,expected)
    (out/'analytical_matrix.json').write_text(json.dumps({'cases':matrix,'blocked':['Generic analytical_point_estimate/lower/upper/status variants require Agent 5.1 exact per-export selector contract.','Cannibalisation full-scope selector requires joint confirmation.']},indent=2),encoding='utf-8')
    print(f'{len(expected)} expected analytical cases; no native DAX executed')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('validated_import',type=Path)
    p.add_argument('output',type=Path)
    a=p.parse_args()
    run(a.validated_import,a.output)


if __name__=='__main__':
    main()

"""Generate bounded, deterministic verification of every delivered analytical readout."""
import argparse
from collections import defaultdict
import json
from pathlib import Path

from phase5_analytical_cases import load_import, row_query
from phase5_oracle import write_expected
from phase5_validate_import import SCHEMA, parse, require

MAP = SCHEMA.with_name('analytical-readouts.json')


def comparison_kind(spec, row):
    """The source semantic unit, not formatting, controls exact vs approximate."""
    col=spec['column']
    table=spec['table']
    if table=='a_n01_reconciliation' and col in ('observed','expected','difference'):
        return 'count' if row['control_id'].startswith('detail_vs_') else 'money'
    if table in ('a_n01_commercial','a_n01_segments','a_n01_dining_revenue') and col in ('point_estimate','numerator'):
        if row.get('unit')=='USD' and row.get('method') in ('descriptive','exact_aggregation'):
            return 'money'
    if col=='point_estimate' and row.get('unit') in ('guest-days','berth-days','slots','reservations','events'):
        return 'count'
    return spec['kind']


def generate(data, mapping, out, *, allowed=None, role='director'):
    ships=sorted(r['ship_key'] for r in data['n01_coverage'] if r['ship_key'] is not None)
    require(len(ships)==2 and len(set(ships))==2,'invalid fleet')
    allowed=ships if allowed is None else allowed
    require(set(allowed)<=set(ships),'unknown role ship')
    out.mkdir(parents=True,exist_ok=False)
    records=[]
    cases=[]
    by_table=defaultdict(list)
    for name,spec in mapping.items():
        by_table[spec['table']].append((name,spec))
    for table, specs in by_table.items():
        rows=data[table[2:]]
        keys=specs[0][1]['grain_selector']
        require(all(spec['grain_selector']==keys for _,spec in specs),'inconsistent table grain')
        groups=defaultdict(list)
        for r in rows:
            groups[tuple(r[k] for k in keys)].append(r)
        require(all(len(g)==1 for g in groups.values()), f'nonunique source grain: {table}')
        # Each measure: one non-null and one null row per available scope, plus
        # ambiguous and empty contexts. Restricted role checks exercise the same
        # requested rows; expectation is BLANK if the scope is unauthorized.
        queries=[]
        def add(name,spec,row,label,selectors,ship_keys,value,extra=None):
            case=f'{role}_{table}_{label}'
            kind=comparison_kind(spec,row) if row is not None else spec['kind']
            records.append({'case_id':case,'metric_id':name,'kind':kind,
                'is_blank':str(value is None).lower(),'value':'' if value is None else str(value),
                'status':'expected'})
            cases.append({'case_id':case,'metric_id':name,'table':table,'selectors':selectors,
                          'ship_keys':ship_keys,'role':role,'extra':extra or {}})
            query=row_query(case,name,selectors,table,kind,ship_keys,extra).strip()
            queries.append(query.removeprefix('EVALUATE '))
        for name,spec in specs:
            col=spec['column']
            for ship in [None,*ships]:
                scope=[r for r in rows if r['ship_key']==ship]
                selected=ships if ship is None else [ship]
                authorized=set(selected)<=set(allowed)
                for missing in (False,True):
                    row=next((r for r in scope if (r[col] is None)==missing),None)
                    if row is None:
                        continue
                    filters={k:[row[k]] for k in keys}
                    suffix=f'{"fleet" if ship is None else ship}_{"null" if missing else "value"}'
                    add(name,spec,row,suffix,filters,selected,row[col] if authorized else None)
            # An exact single row cannot be read under an incompatible ship or service date.
            row=next((r for r in rows if r['ship_key'] is not None and r[col] is not None),rows[0])
            selected=ships if row['ship_key'] is None else [row['ship_key']]
            filters={k:[row[k]] for k in keys}
            incompatible=[x for x in ships if x!=row['ship_key']] if row['ship_key'] else ships[:1]
            add(name,spec,row,'incompatible_ship',filters,incompatible,None)
            add(name,spec,row,'unsupported_service_date',filters,selected,None,
                {'dim_date':{'date_key':['2025-01-01']}})
            add(name,spec,row,'no_row',{'ship_key':['__absent__']},selected,None)
            multi=next((s for s in [None,*ships] if sum(r['ship_key']==s for r in rows)>1),'absent')
            if multi!='absent':
                add(name,spec,row,'ambiguous',{'ship_key':[multi]},ships if multi is None else [multi],None)
        # Keep DAX batches bounded. One exported CSV per batch; no handwritten duplicates.
        for i in range(0,len(queries),30):
            batch=queries[i:i+30]
            (out/f'{table}_{i//30:03d}.dax').write_text(
                'EVALUATE\n'+('UNION(\n'+',\n'.join(batch)+'\n)' if len(batch)>1 else batch[0])+'\n',
                encoding='utf-8')
    require(len({(r['case_id'],r['metric_id']) for r in records})==len(records),'duplicate case')
    write_expected(out,records)
    (out/'matrix.json').write_text(json.dumps({'role':role,'cases':cases},indent=2),encoding='utf-8')
    return len(records)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('validated_import',type=Path)
    p.add_argument('output',type=Path)
    args=p.parse_args()
    data=load_import(args.validated_import)
    mapping=parse(MAP.read_bytes())['measures']
    require(len(mapping)==445,'delivered model readout inventory mismatch')
    # Determine actual keys from the accepted coverage/ship ID, not guessed hashes.
    by_id={r['ship_id']:r['ship_key'] for r in data['n01_coverage'] if r['ship_key'] is not None}
    dawn=[v for k,v in by_id.items() if 'dawn' in k.lower()]
    horizon=[v for k,v in by_id.items() if 'horizon' in k.lower()]
    require(len(dawn)==len(horizon)==1 and dawn!=horizon,'cannot resolve ship identity')
    results={role:generate(data,mapping,args.output/role,allowed=allowed,role=role)
        for role,allowed in [('director',None),('dawn',dawn),('horizon',horizon),('unknown',[])]}
    print(results,'expected cases only; no native DAX executed')


if __name__=='__main__':
    main()

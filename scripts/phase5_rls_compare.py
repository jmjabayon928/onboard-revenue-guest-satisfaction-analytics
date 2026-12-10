"""Compare role-effective table counts; never infer a missing group is zero."""
import argparse
import csv
import json
from pathlib import Path

from phase5_validate_import import SCHEMA, parse, require
from phase5_final_contract import TABLE, ROLE_COUNTS

INV=SCHEMA.with_name('rls-inventory.json')
TOTAL='<ALL_ROWS>'
NULL='<FLEET_OR_NULL>'
GLOBAL='<NO_SHIP_COLUMN>'


def read(path, inventory):
    with Path(path).open(encoding='utf-8-sig',newline='') as f:
        reader=csv.DictReader(f)
        cols=[c.strip('[]') for c in reader.fieldnames or []]
        require(cols==['table_name','ship_key','row_count'],'RLS CSV schema mismatch')
        reader.fieldnames=cols
        rows={}
        for r in reader:
            key=(r['table_name'],r['ship_key'])
            require(key not in rows and key[0] in inventory['tables'],'duplicate/unexpected group')
            count=int(r['row_count'])
            require(count>=0,'negative row count')
            rows[key]=count
    require({t for t,k in rows if k==TOTAL}==set(inventory['tables']),'missing explicit table totals')
    for table in inventory['tables']:
        total=rows[table,TOTAL]
        groups=[n for (t,k),n in rows.items() if t==table and k!=TOTAL]
        # Technical anchors only have explicit total; other tables have group data.
        if table not in inventory['technical']:
            require(sum(groups)==total,f'{table}: missing or excess group rows')
        if table not in inventory['ship_bearing'] and table not in inventory['technical']:
            require((table,GLOBAL) in rows,f'{table}: missing global group')
    return rows


def check_role(reference, actual, allowed, all_ships, inventory, *, shared_product_count):
    allowed=set(allowed)
    all_ships=set(all_ships)
    require(allowed<=all_ships,'invalid allowed set')
    expected={}
    for table in inventory['tables']:
        if table in inventory['technical']:
            n=inventory['technical'][table]['authorized' if allowed else 'unknown']
        elif table not in inventory['ship_bearing']:
            n=reference[table,GLOBAL] if allowed else 0
            expected[table,GLOBAL]=n
        else:
            for ship in allowed:
                if (table,ship) in reference:
                    expected[table,ship]=reference[table,ship]
            # A nullable product can be genuinely global. Require independently
            # evidenced count from source label+usage mapping, not a model guess.
            if allowed==all_ships and (table,NULL) in reference:
                expected[table,NULL]=reference[table,NULL]
            elif allowed and table=='dim_product' and shared_product_count>0:
                expected[table,NULL]=shared_product_count
            n=sum(v for (t,k),v in expected.items() if t==table and k!=TOTAL)
        expected[table,TOTAL]=n
    # Zero-row ship groups may be absent, but a required positive group may not.
    # Global groups and table totals must always be present, including zero.
    for key,count in expected.items():
        if key[1] in (TOTAL,GLOBAL) or count:
            require(key in actual and actual[key]==count,f'{key}: count mismatch or missing group')
    for key,count in actual.items():
        require(key in expected and expected[key]==count,f'{key}: unauthorized or unexpected group')
    return len(inventory['tables'])


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('director',type=Path)
    p.add_argument('dawn',type=Path)
    p.add_argument('horizon',type=Path)
    p.add_argument('unknown',type=Path)
    p.add_argument('--dawn-key',required=True)
    p.add_argument('--horizon-key',required=True)
    p.add_argument('--shared-product-count',type=int,required=True)
    a=p.parse_args()
    inv=parse(INV.read_bytes())
    ships=[a.dawn_key,a.horizon_key]
    require(len(set(ships))==2 and a.shared_product_count>=0,'invalid owner scope evidence')
    director=read(a.director,inv)
    require({k for (t,k),n in director.items() if t=='dim_ship' and k!=TOTAL and n>0}==set(ships),'director fleet mismatch')
    results={role:check_role(director,read(path,inv),allowed,ships,inv,
                             shared_product_count=a.shared_product_count)
             for role,path,allowed in [('director',a.director,ships),('dawn',a.dawn,ships[:1]),
                                       ('horizon',a.horizon,ships[1:]),('unknown',a.unknown,[])]}
    for role,path,allowed in [('director',a.director,ships),('dawn',a.dawn,ships[:1]),
                              ('horizon',a.horizon,ships[1:]),('unknown',a.unknown,[])]:
        counts=read(path,inv)
        require(counts[TABLE,TOTAL]==ROLE_COUNTS[role], 'supplementary role total differs')
        require(counts.get((TABLE,NULL),0)==(3 if role=='director' else 0), 'supplementary fleet rows leaked')
    print(json.dumps(results,indent=2))
    print('Count comparisons only. Identity and effective View-as evidence must be certified separately.')


if __name__=='__main__':
    main()

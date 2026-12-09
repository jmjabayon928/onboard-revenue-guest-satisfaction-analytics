"""Strict expected/actual evidence comparator. No missing case can pass."""
import argparse
import csv
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path

from phase5_validate_import import require

REL = Decimal('0.0001')
ABS = Decimal('0.00000001')


def compare_value(kind, expected_blank, expected, actual_blank, actual):
    if expected_blank != actual_blank:
        return False
    if expected_blank:
        return actual == '' and expected == ''
    if kind == 'text':
        return expected == actual
    try:
        a,b = Decimal(expected), Decimal(actual)
    except (InvalidOperation, ValueError):
        return False
    if not a.is_finite() or not b.is_finite():
        return False
    if kind == 'count':
        return a == b and a == a.to_integral_value()
    if kind == 'money':
        return a == b and a == a.quantize(Decimal('0.01'))
    if kind == 'number':
        return abs(a-b) <= max(ABS, abs(a)*REL)
    raise ValueError(f'unknown comparison kind {kind}')


def blank(v):
    require(v.lower() in ('true','false'), f'invalid explicit blank flag {v}')
    return v.lower() == 'true'


def records(path):
    with Path(path).open(encoding='utf-8-sig',newline='') as f:
        r=csv.DictReader(f)
        # Desktop may export named ROW columns surrounded by square brackets.
        fields=[x.strip('[]') for x in (r.fieldnames or [])]
        require(len(fields)==len(set(fields)), 'duplicate output columns')
        require({'case_id','metric_id','is_blank','value'} <= set(fields), 'missing required columns')
        for row in r:
            require(None not in row and all(v is not None for v in row.values()), 'malformed CSV row')
            yield {k.strip('[]'):v for k,v in row.items()}


def indexed(rows):
    out={}
    for row in rows:
        key=(row['case_id'],row['metric_id'])
        require(all(key) and key not in out, f'duplicate or empty test key {key}')
        out[key]=row
    return out


def compare(expected_file, actual_files):
    exp=indexed(records(expected_file))
    act=indexed(r for p in actual_files for r in records(p))
    require(bool(exp), 'empty expected matrix')
    results=[]
    for key in sorted(exp.keys() | act.keys()):
        e,a=exp.get(key),act.get(key)
        status='missing_actual' if a is None else 'unexpected_actual' if e is None else 'fail'
        if e is not None and a is not None:
            require(e.get('status')=='expected', f'non-executable expected case {key}')
            if compare_value(e['kind'],blank(e['is_blank']),e['value'],blank(a['is_blank']),a['value']):
                status='pass'
        results.append({'case_id':key[0],'metric_id':key[1],'expected':e,'actual':a,'status':status})
    return results


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('expected',type=Path)
    p.add_argument('actual_directory',type=Path)
    p.add_argument('report',type=Path)
    args=p.parse_args()
    result=compare(args.expected,sorted(args.actual_directory.glob('*.csv')))
    n=sum(r['status']=='pass' for r in result)
    args.report.write_text(json.dumps({'passed':n,'total':len(result),'relative_tolerance':str(REL),
        'absolute_tolerance':str(ABS),'results':result},indent=2),encoding='utf-8')
    print(f'{n}/{len(result)} matched')
    raise SystemExit(0 if n==len(result) else 1)


if __name__=='__main__':
    main()

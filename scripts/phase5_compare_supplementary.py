"""Compare all 39 supplementary fields and row multiplicities per effective role."""
import argparse
import csv
import json
from pathlib import Path

from phase5_analytical_cases import load_import
from phase5_compare_import import partition, compare_value
from phase5_final_contract import accepted_supplementary, ship_roles, visible_rows, TABLE, METADATA
from phase5_validate_conversion import CONTRACT
from phase5_validate_import import parse, require


def compare_rows(expected, actual, columns):
    kinds = {c: {'integer': 'count', 'number': 'number', 'decimal_text': 'number',
                 'string': 'text'}[k] for c, k in columns.items()}
    a = partition(TABLE, actual, list(columns), kinds, True)
    e = partition(TABLE, expected, list(columns), kinds)
    require(a.keys() == e.keys(), 'supplementary categorical/null/exact count mismatch')
    for key, ev in e.items():
        av = a[key]
        require(len(ev) == len(av), 'supplementary multiplicity mismatch')
        for x, y in zip(sorted(ev), sorted(av), strict=True):
            require(all(compare_value('number', False, str(i), False, str(j))
                        for i, j in zip(x, y, strict=True)), 'supplementary estimate mismatch')
    return len(expected)


def read_rows(path, columns):
    with path.open(encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        fields = [x.strip('[]') for x in reader.fieldnames or []]
        require(len(fields) == len(set(fields)) and set(fields) == set(columns) |
                {'__blank_'+c for c in columns}, 'supplementary CSV column mismatch')
        rows = []
        for row in reader:
            require(None not in row and all(v is not None for v in row.values()), 'malformed CSV')
            rows.append({k.strip('[]'): v for k, v in row.items()})
        return rows


def metadata_query():
    return "EVALUATE SELECTCOLUMNS('_ImportMetadata',\n" + ',\n'.join(
        f'"{c}", \'_ImportMetadata\'[{c}]' for c in METADATA) + '\n)\n'


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('original', type=Path)
    p.add_argument('supplementary', type=Path)
    p.add_argument('native', type=Path, help='directory containing director/dawn/horizon/unknown raw CSVs')
    p.add_argument('report', type=Path)
    a = p.parse_args()
    rows = accepted_supplementary(a.supplementary)
    roles = ship_roles(load_import(a.original))
    columns = parse(CONTRACT.read_bytes())['columns']
    result = {}
    for role in roles:
        folder = a.native/role
        n = compare_rows(visible_rows(rows, role, roles), read_rows(folder/(TABLE+'.csv'), columns), columns)
        with (folder/'supplementary_metadata.csv').open(encoding='utf-8-sig', newline='') as f:
            reader = csv.DictReader(f)
            fields = [c.strip('[]') for c in reader.fieldnames or []]
            require(set(fields) == set(METADATA) and len(fields) == len(METADATA), 'metadata columns')
            actual = [{k.strip('[]'): v for k, v in row.items()} for row in reader]
        require(actual == ([METADATA] if roles[role] else []), 'metadata value or visibility mismatch')
        result[role] = {'rows': n, 'metadata': 'matched'}
    require(not a.report.exists(), 'report already exists')
    a.report.write_text(json.dumps({'status': 'native_csv_comparison_only', 'roles': result}, indent=2)+'\n')
    print(result)


if __name__ == '__main__':
    main()

"""Compare actual Desktop DMV inventory to exact final source, not a report title."""
import argparse
import csv
from pathlib import Path
import re

from phase5_validate_import import SCHEMA, parse, require
from phase5_native_batches import ROOT


def read_csv(path):
    with path.open(encoding='utf-8-sig', newline='') as f:
        return [{k.strip('[]'): v for k,v in row.items()} for row in csv.DictReader(f)]


def normalize_dax(expr):
    # Whitespace outside quoted names and literals is serialization, not logic.
    # Preserve literal contents and doubled quote escaping. No expression evaluation.
    parts = re.findall(r'"(?:[^"]|"")*"|\'(?:[^\']|\'\')*\'|[^\s"\']+', expr.strip())
    return ''.join(parts)


def source_measures(text):
    rows = {}
    for m in re.finditer(r"^\tmeasure '([^']+)' =\s*\n((?:\t\t\t[^\n]*\n)+)((?:\t\t[^\n]*\n)*)", text, re.M):
        name, expression, properties = m.groups()
        fmt = re.search(r'^\t\tformatString: (.*)$', properties, re.M)
        require(name not in rows, 'duplicate measure in TMDL')
        rows[name] = (normalize_dax(expression), fmt.group(1) if fmt else None)
    require(len(rows) == 587, f'expected 587 source measures, found {len(rows)}')
    return rows


def verify(folder, root=ROOT):
    inventory = parse(SCHEMA.with_name('rls-inventory.json').read_bytes())
    tables = read_csv(folder/'tables.csv')
    require(len(tables) == 85 and {r['Name'] for r in tables} == set(inventory['tables']), 'opened model table inventory differs')
    require(len(read_csv(folder/'relationships.csv')) == 71, 'opened model relationship inventory differs')
    source = source_measures((root/'powerbi/OnboardRevenue.SemanticModel/definition/tables/_Measures.tmdl').read_text(encoding='utf-8-sig'))
    actual = read_csv(folder/'measures.csv')
    require(len(actual) == len(source) and {r['Name'] for r in actual} == set(source), 'opened model measure inventory differs')
    for row in actual:
        expr, fmt = source[row['Name']]
        require(normalize_dax(row['Expression']) == expr, f"opened model expression differs: {row['Name']}")
        if fmt is not None:
            require(row['FormatString'] == fmt, f"opened model format differs: {row['Name']}")
    return len(actual)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder', type=Path)
    print(verify(p.parse_args().folder), 'measure expressions matched; metadata-only identity check, NOT RLS')

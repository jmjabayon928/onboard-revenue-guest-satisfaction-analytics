"""Package generated DAX rows for Desktop Query View; verify native exports, not execute DAX.

No connection to Desktop is attempted. Role simulation must be demonstrated in
Desktop before any role-labelled evidence can be accepted.
"""
import argparse
import csv
import json
from pathlib import Path
import re
import subprocess

from phase5_analytical_cases import load_import
from phase5_final_contract import MODEL_COMMIT, METADATA, accepted_supplementary, ship_roles
from phase5_compare import compare, indexed, records
from phase5_validate_import import SCHEMA, digest, parse, require

ROOT = Path(__file__).resolve().parents[1]
ROLES = {'director': 'director@aurelia.example', 'dawn': 'dawn.manager@aurelia.example',
         'horizon': 'horizon.manager@aurelia.example', 'unknown': 'unknown@aurelia.example'}
ROW = re.compile(r'^ROW\("case_id", "((?:[^"\n]|"")*)", "metric_id", "((?:[^"\n]|"")*)",')


def git_identity(commit, tree):
    def git(*args):
        return subprocess.check_output(['git', *args], cwd=ROOT, text=True).strip()
    require(re.fullmatch('[0-9a-f]{40}', commit) and re.fullmatch('[0-9a-f]{40}', tree),
            'invalid approved revision')
    require(git('rev-parse', 'HEAD') == commit and git('rev-parse', 'HEAD^{tree}') == tree
            and not git('status', '--porcelain', '--untracked-files=all'),
            'wrong or dirty approved integration checkout')
    require(subprocess.run(['git', 'diff', '--quiet', MODEL_COMMIT, 'HEAD', '--',
                            'powerbi/OnboardRevenue.SemanticModel', 'powerbi/OnboardRevenue.pbip'],
                           cwd=ROOT).returncode == 0, 'final model source differs from approved candidate')
    pbip = ROOT / 'powerbi/OnboardRevenue.pbip'
    require(pbip.is_file(), 'approved integrated PBIP absent')
    return str(pbip.resolve())


def extract(folder):
    """Only accept existing generated ROW/UNION grammar; no arbitrary DAX rewriting."""
    rows = {}
    for path in sorted(folder.glob('*.dax')):
        content = path.read_text(encoding='utf-8').strip()
        require(content.startswith('EVALUATE'), f'unexpected query shape: {path.name}')
        content = content.removeprefix('EVALUATE').strip()
        lines = content.splitlines()
        if lines[0] == 'UNION(':
            require(lines[-1] == ')' or (lines[-2] == ')' and
                    lines[-1] == 'ORDER BY [metric_id]'), 'unexpected UNION ending')
            lines = lines[1:-2] if lines[-1].startswith('ORDER BY') else lines[1:-1]
        for line in lines:
            expr = line.removesuffix(',')
            m = ROW.match(expr)
            require(m is not None and expr.endswith(')'), f'unexpected generated ROW: {path.name}')
            key = tuple(x.replace('""', '"') for x in m.groups())
            require(key not in rows, f'duplicate generated case: {key}')
            rows[key] = expr
    expected = indexed(records(folder/'expected.csv'))
    require(set(expected) == set(rows) and bool(rows), 'query/expected case inventory differs')
    return rows


def wrap(rows):
    """Evaluate role/metadata outside ROW filters. Preserve original expected row expressions."""
    body = 'UNION(\n' + ',\n'.join(rows) + '\n)' if len(rows) > 1 else rows[0]
    # All five final supplementary metadata fields are independently pinned.
    supplementary_vars = ''.join(f"VAR Supplementary{i} = SELECTEDVALUE('_ImportMetadata'[{c}])\n"
                                 for i, c in enumerate(METADATA))
    supplementary_cols = ''.join(f', "native_{c}", COALESCE(Supplementary{i},"")'
                                 for i, c in enumerate(METADATA))
    return ('EVALUATE\n'
            'VAR NativeIdentity = LOWER(TRIM(USERPRINCIPALNAME()))\n'
            'VAR NativeShips = CONCATENATEX(VALUES(\'dim_ship\'[ship_key]), '
            '\'dim_ship\'[ship_key], "|", \'dim_ship\'[ship_key], ASC)\n'
            'VAR NativeFactShips = CONCATENATEX(VALUES(\'fct_sailing_day\'[ship_key]), '
            '\'fct_sailing_day\'[ship_key], "|", \'fct_sailing_day\'[ship_key], ASC)\n'
            'VAR NativeBuild = SELECTEDVALUE(\'_ImportMetadata\'[build_id])\n'
            'VAR NativeManifest = SELECTEDVALUE(\'_ImportMetadata\'[manifest_sha256])\n'
            'VAR NativePackage = SELECTEDVALUE(\'_ImportMetadata\'[package_sha256])\n'
            'VAR NativeRun = SELECTEDVALUE(\'_ImportMetadata\'[run_id])\n'
            'VAR NativeWarehouse = SELECTEDVALUE(\'_ImportMetadata\'[warehouse_git_commit])\n'
            'VAR NativeNotebook = SELECTEDVALUE(\'_ImportMetadata\'[notebook_git_commit])\n'
            + supplementary_vars + 'RETURN ADDCOLUMNS(\n' + body + ',\n'
            '"native_identity", NativeIdentity, "native_ship_keys", COALESCE(NativeShips,""),\n'
            '"native_fact_ship_keys", COALESCE(NativeFactShips,""), '
            '"native_build", COALESCE(NativeBuild,""),\n'
            '"native_manifest", COALESCE(NativeManifest,""), '
            '"native_package", COALESCE(NativePackage,""), '
            '"native_run", COALESCE(NativeRun,""), '
            '"native_warehouse", COALESCE(NativeWarehouse,""), '
            '"native_notebook", COALESCE(NativeNotebook,"")' + supplementary_cols + ')\n')


def plan(folder, output, role, allowed, ident, *, commit, tree, pbip, size=30):
    require(1 <= size <= 30, 'batch cap is 30 cases')
    rows = extract(folder)
    output.mkdir(parents=True, exist_ok=False)
    exp = (folder/'expected.csv').read_bytes()
    (output/'expected.csv').write_bytes(exp)
    keys = sorted(rows)
    batches = {}
    for i in range(0, len(keys), size):
        selected = keys[i:i+size]
        name = f'batch_{i//size:04d}'
        raw = wrap([rows[k] for k in selected]).encode('utf-8')
        (output/(name+'.dax')).write_bytes(raw)
        batches[name] = {'sha256': digest(raw), 'keys': selected}
    expected_native = {'native_identity': ROLES[role],
                       'native_ship_keys': '|'.join(sorted(allowed)),
                       'native_fact_ship_keys': '|'.join(sorted(allowed)),
                       'native_build': ident['build_id'] if allowed else '',
                       'native_manifest': ident['manifest_sha256'] if allowed else '',
                       'native_package': ident['package_sha256'] if allowed else '',
                       'native_run': ident['run_id'] if allowed else '',
                       'native_warehouse': ident['warehouse_git_commit'] if allowed else '',
                       'native_notebook': ident['notebook_git_commit'] if allowed else ''}
    expected_native.update({'native_'+k: v if allowed else '' for k,v in METADATA.items()})
    manifest = {'status': 'queries_prepared_not_executed', 'role': role,
                'commit': commit, 'tree': tree, 'pbip': pbip,
                'case_count': len(keys), 'expected_sha256': digest(exp),
                'expected_native': expected_native, 'batches': batches}
    (output/'batch_manifest.json').write_text(json.dumps(manifest, indent=2)+'\n', encoding='utf-8')
    return manifest


def verify(folder, actual, manifest):
    exp = folder/'expected.csv'
    require(digest(exp.read_bytes()) == manifest['expected_sha256'], 'expected evidence altered')
    batches = manifest['batches']
    require({p.stem for p in actual.glob('*.csv')} == set(batches), 'missing/extra native batch export')
    require({p.stem for p in folder.glob('*.dax')} == set(batches), 'missing/extra query batch')
    for name, batch in batches.items():
        require(digest((folder/(name+'.dax')).read_bytes()) == batch['sha256'], 'query batch altered')
        path = actual/(name+'.csv')
        with path.open(encoding='utf-8-sig', newline='') as f:
            reader = csv.DictReader(f)
            cols = [c.strip('[]') for c in reader.fieldnames or []]
            require(len(cols) == len(set(cols)) and set(manifest['expected_native']) <= set(cols),
                    'native role/model identity columns absent')
            for row in reader:
                normalized = {k.strip('[]'): v for k, v in row.items()}
                for key, value in manifest['expected_native'].items():
                    require(normalized[key] == value, f'native identity/scope mismatch: {name} {key}')
        require(set(indexed(records(path))) == {tuple(k) for k in batch['keys']}, 'wrong batch case coverage')
    result = compare(exp, sorted(actual.glob('*.csv')))
    require(len(result) == manifest['case_count'], 'native case count mismatch')
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='cmd', required=True)
    a = sub.add_parser('prepare')
    a.add_argument('generated', type=Path)
    a.add_argument('validated_import', type=Path)
    a.add_argument('output', type=Path)
    a.add_argument('--supplementary', required=True, type=Path)
    a.add_argument('--role', required=True, choices=ROLES)
    a.add_argument('--commit', required=True)
    a.add_argument('--tree', required=True)
    b = sub.add_parser('verify')
    b.add_argument('batch_dir', type=Path)
    b.add_argument('actual', type=Path)
    b.add_argument('report', type=Path)
    args = p.parse_args()
    if args.cmd == 'prepare':
        path = git_identity(args.commit, args.tree)
        data = load_import(args.validated_import)
        accepted_supplementary(args.supplementary)
        ident = parse(SCHEMA.read_bytes())
        allowed = ship_roles(data)[args.role]
        require(len(allowed) == (2 if args.role == 'director' else 0 if args.role == 'unknown' else 1),
                'unresolved role ship')
        require(not args.output.resolve().is_relative_to(ROOT), 'batch evidence must be external')
        result = plan(args.generated, args.output, args.role, allowed,
                      {**ident['identity'], 'package_sha256': ident['package_sha256']},
                      commit=args.commit, tree=args.tree, pbip=path)
        print(result['case_count'], 'cases in', len(result['batches']), 'batches; native pending')
    else:
        manifest = parse((args.batch_dir/'batch_manifest.json').read_bytes())
        require(git_identity(manifest['commit'], manifest['tree']) == manifest['pbip'],
                'approved PBIP path changed')
        result = verify(args.batch_dir, args.actual, manifest)
        n = sum(r['status'] == 'pass' for r in result)
        require(not args.report.exists(), 'report already exists')
        args.report.write_text(json.dumps({'status': 'native_csv_comparison_only',
                                           'passed': n, 'total': len(result),
                                           'results': result}, indent=2), encoding='utf-8')
        print(n, '/', len(result), 'matched; retain Desktop role and refresh receipts')
        raise SystemExit(0 if n == len(result) else 1)


if __name__ == '__main__':
    main()

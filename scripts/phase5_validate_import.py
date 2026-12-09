"""Validate an explicitly accepted analytical package; publish only exact JSON bytes."""
import argparse
import csv
import hashlib
import io
import json
import math
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import shutil
import tempfile
import zipfile


ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / 'powerbi/contracts/analytical-schema.json'


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f'duplicate JSON key: {key}')
        result[key] = value
    return result


def parse(data):
    def invalid(value):
        raise ValueError(f'nonfinite JSON: {value}')
    return json.loads(data, object_pairs_hook=unique_object, parse_constant=invalid)


def check_pair(raw, csv_raw, spec, identity):
    obj = parse(raw)
    require(set(obj) == {'identity', 'columns', 'rows'}, 'unexpected export object')
    require(obj['identity'] == identity, 'export identity mismatch')
    columns = list(spec['columns'])
    require(obj['columns'] == columns, 'column inventory/order mismatch')
    rows = obj['rows']
    require(isinstance(rows, list) and len(rows) == spec['row_count'], 'row count mismatch')
    reader = csv.reader(io.StringIO(csv_raw.decode('utf-8'), newline=''), strict=True)
    require(next(reader, None) == columns, 'CSV header mismatch')
    for i, row in enumerate(rows):
        require(isinstance(row, dict) and set(row) == set(columns), f'row schema {i}')
        require(all(row.get(k) == v for k, v in identity.items()), f'row provenance {i}')
        for c, value in row.items():
            if value is None:
                continue
            observed = spec['columns'][c].split(', ')
            require(type(value).__name__ in observed, f'wrong JSON type {c} row {i}')
            require(not isinstance(value, float) or math.isfinite(value), f'nonfinite {c}')
        expected = ['' if row[c] is None else str(row[c]) for c in columns]
        require(next(reader, None) == expected, f'CSV/JSON parity row {i}')
    require(next(reader, None) is None, 'extra CSV rows')
    return len(rows)


def validate(package, schema, output_root):
    raw = Path(package).read_bytes()
    require(digest(raw) == schema['package_sha256'], 'unaccepted ZIP SHA256')
    ident = schema['identity']
    exports = schema['exports']
    require(len(exports) == 43 and ident['notebook_git_clean'] is True, 'invalid frozen contract')
    build = ident['build_id']
    require(str(__import__('uuid').UUID(build)) == build, 'invalid build ID')
    target = Path(output_root) / build
    require(not target.exists(), 'build directory already exists; no overwrite')
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        names = archive.namelist()
        require(len(names) == len(set(n.casefold() for n in names)), 'duplicate archive paths')
        for n in names:
            path = PurePosixPath(n)
            require(not path.is_absolute() and '..' not in path.parts and '\\' not in n
                    and ':' not in n and str(path) == n, f'unsafe path {n}')
        acceptance = f'verification/accepted-{build}.json'
        warehouse_keys = ('environment', 'run_id', 'build_id', 'cutoff', 'manifest_sha256',
                          'warehouse_git_commit', 'warehouse_git_tree')
        expected_warehouse = {k: ident[k] for k in warehouse_keys}
        a = parse(archive.read(acceptance))
        require(a == {'status': 'accepted', **expected_warehouse}, 'accepted warehouse receipt mismatch')
        w = parse(archive.read('verification/warehouse-remediation-verification.json'))
        g = parse(archive.read('verification/regeneration-verification.json'))
        r = parse(archive.read('verification/phase4-analysis-verification.json'))
        require(w['status'] == 'accepted' and w['dbt_total_passed'] == 155, 'warehouse receipt not accepted')
        require(g['status'] == 'generated_and_hash_verified_not_loaded', 'regeneration receipt mismatch')
        for receipt in (w, r):
            for key in ('warehouse_git_commit', 'warehouse_git_tree', 'run_id'):
                require(receipt[key] == ident[key], f'receipt {key}')
            require(receipt['analysis_git_commit'] == ident['notebook_git_commit'] and
                    receipt['analysis_git_tree'] == ident['notebook_git_tree'], 'analysis receipt mismatch')
        require(w['build_id'] == r['warehouse_build'] == build, 'receipt build mismatch')
        require(w['corrected_manifest_sha256'] == g['corrected_manifest_sha256'] ==
                r['manifest_sha256'] == ident['manifest_sha256'], 'manifest mismatch')
        require(w['original_manifest_sha256'] == g['original_manifest_sha256'], 'original manifest mismatch')
        require(g['candidate'] == ident['notebook_git_commit'] and g['tree'] == ident['notebook_git_tree'],
                'regeneration source mismatch')
        require(r['status'] == 'pass' and r['notebooks_passed'] == 4 and r['export_pairs_passed'] == 43,
                'analysis receipt incomplete')
        expected_paths = {spec['path'] for spec in exports.values()}
        expected_paths |= {p[:-5] + '.csv' for p in expected_paths.copy()}
        groups = {spec['path'].split('/')[0] for spec in exports.values()}
        require(set(r['completed']) == groups, 'notebook inventory mismatch')
        expected_paths |= {f'{group}/{group}.executed.ipynb' for group in groups}
        hashes = {}
        for group, receipt in r['completed'].items():
            require(receipt['status'] == 'pass' and receipt['source_commit'] == ident['notebook_git_commit']
                    and receipt['source_tree'] == ident['notebook_git_tree'], 'notebook receipt mismatch')
            require(receipt['exports'] == {name: spec['row_count'] for name, spec in exports.items()
                    if spec['path'].startswith(group + '/')}, 'receipt export inventory mismatch')
            for path, sha in receipt['sha256'].items():
                key = f'{group}/{PureWindowsPath(path).name}'
                require(key not in hashes, 'duplicate receipt artifact')
                hashes[key] = sha
        require(len(hashes) == 90 and set(hashes) == expected_paths, 'artifact inventory mismatch')
        require(set(names) == expected_paths | {acceptance, 'verification/warehouse-remediation-verification.json',
                'verification/regeneration-verification.json', 'verification/phase4-analysis-verification.json'},
                'ZIP inventory mismatch')
        for path, sha in hashes.items():
            require(digest(archive.read(path)) == sha, f'artifact hash mismatch: {path}')
        manifest = {'schema_version': 1, 'status': 'validated', 'identity': ident,
                    'package_sha256': schema['package_sha256'], 'exports': {}}
        for name, spec in exports.items():
            path = spec['path']
            count = check_pair(archive.read(path), archive.read(path[:-5] + '.csv'), spec, ident)
            manifest['exports'][name] = {'file': name + '.json', 'sha256': hashes[path],
                                         'row_count': count, 'columns': list(spec['columns'])}
        target.parent.mkdir(parents=True, exist_ok=True)
        stage = Path(tempfile.mkdtemp(prefix='.phase5-', dir=target.parent))
        try:
            for name, spec in exports.items():
                (stage / (name + '.json')).write_bytes(archive.read(spec['path']))
            (stage / 'import_manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
            require(not target.exists(), 'build directory already exists')
            # Exclusive directory reservation is unnecessary for the single-owner runner;
            # never replace a populated directory. Windows rename rejects existing targets.
            os.rename(stage, target)
        finally:
            if stage.exists():
                shutil.rmtree(stage)
    return manifest


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('package', type=Path)
    p.add_argument('output_root', type=Path)
    args = p.parse_args()
    manifest = validate(args.package, parse(SCHEMA.read_bytes()), args.output_root)
    print(f"VALIDATED {len(manifest['exports'])} pairs, 90 hashes, "
          f"{sum(x['row_count'] for x in manifest['exports'].values())} rows; build {manifest['identity']['build_id']}")


if __name__ == '__main__':
    main()

"""Prepare one batch plan per role; retain every expected case and original raw export."""
import argparse
import shutil
from pathlib import Path

from phase5_analytical_cases import load_import, run
from phase5_compare import indexed, records
from phase5_conversion_cases import generate_cases
from phase5_final_contract import accepted_supplementary, ship_roles, TABLE
from phase5_guard_cases import generate as guards
from phase5_native_batches import extract, git_identity, plan, ROOT
from phase5_oracle import write_expected
from phase5_readout_cases import MAP, generate as readouts
from phase5_selector_cases import generate as selectors
from phase5_validate_import import SCHEMA, parse, require, digest
import json


def prepare(original, supplementary, oracle, out, commit, tree):
    pbip = git_identity(commit, tree)
    require(not out.resolve().is_relative_to(ROOT), 'evidence must be external')
    data = load_import(original)
    rows = accepted_supplementary(supplementary)
    roles = ship_roles(data)
    schema = parse(SCHEMA.read_bytes())
    require(parse((oracle/'matrix.json').read_bytes())['identity'] == schema['identity'], 'SQL oracle identity mismatch')
    # Preserve SQL trace and results separately; do not refit conversion estimates.
    out.mkdir(parents=True, exist_ok=False)
    generate_cases(rows, roles, out/'conversion')
    selectors(data, rows, out/'selectors')
    run(original, out/'analytical')
    guards(out/'guards')
    mapping = parse(MAP.read_bytes())['measures']
    require(len(mapping) == 445, 'original readout mapping changed')
    summary = {}
    for role, allowed in roles.items():
        n = readouts(data, mapping, out/'readouts'/role, allowed=allowed, role=role)
        require(n == 3163, 'original readout case count changed')
        folders = [out/'readouts'/role, out/'conversion'/role, out/'selectors'/role]
        if role == 'director':
            folders.extend([oracle, out/'analytical', out/'guards'])
        combined = out/'combined'/role
        combined.mkdir(parents=True)
        expected = []
        for i, folder in enumerate(folders):
            extract(folder)
            expected.extend(records(folder/'expected.csv'))
            for path in folder.glob('*.dax'):
                shutil.copyfile(path, combined/(f'{i}_'+path.name))
        indexed(expected)
        write_expected(combined, expected)
        planned = plan(combined, out/'plans'/role, role, allowed,
                       {**schema['identity'], 'package_sha256': schema['package_sha256']},
                       commit=commit, tree=tree, pbip=pbip)
        raw = out/'raw_queries'/role
        raw.mkdir(parents=True)
        names = ['rls_table_counts','rls_identity',TABLE,'supplementary_metadata']
        if role == 'director':
            names.extend('a_'+n for n in schema['exports'])
        raw_files = {}
        for name in names:
            src = ROOT/'powerbi/dax_queries'/(name+'.dax')
            dest = raw/src.name
            shutil.copyfile(src, dest)
            raw_files[name] = digest(dest.read_bytes())
        (raw/'raw_manifest.json').write_text(json.dumps(raw_files, indent=2)+'\n', encoding='utf-8')
        summary[role] = {'original_readouts': n, 'cases': planned['case_count'],
                         'batches': len(planned['batches']), 'raw_queries': len(names)}
    (out/'summary.json').write_text(json.dumps(summary, indent=2)+'\n', encoding='utf-8')
    return summary


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('original','supplementary','oracle','output'):
        p.add_argument(name, type=Path)
    p.add_argument('--commit', required=True)
    p.add_argument('--tree', required=True)
    a = p.parse_args()
    print(prepare(a.original,a.supplementary,a.oracle,a.output,a.commit,a.tree))


if __name__ == '__main__':
    main()

"""Frozen final model/accepted supplementary verification identities (read-only)."""
from collections import Counter
from pathlib import Path

from phase5_validate_conversion import validate, NAME
from phase5_validate_import import SCHEMA, digest, parse, require

MODEL_COMMIT = 'd7a21b331d17e4645740cc6960a3feaefba1c9f1'
MODEL_TREE = '81dc5eaa44818764f1b11e5070dacb2490fd6ce4'
MANIFEST_SHA = 'c7e9c4c6e1f9c51bb068ce1139611fb316af709f018b69a695b92d69b1f66de7'
JSON_SHA = 'f9e32cf247899a2ed35c1f8e951c39b329f889db1923d04193d5b5b31a24df92'
CSV_SHA = '817e8981326f90ddb560e72317254201a044fc427a0a815701c05acecc5e58f3'
SOURCE_COMMIT = '0317fb800bf191cc55988940c3dc1b1e665c461e'
SOURCE_TREE = '900435f52f310e28437e5039513946eb7f284d24'
ESTIMATOR = 'matched-opportunity-itt-bootstrap-v2'
TABLE = 'a_'+NAME
ROLE_COUNTS = {'director': 1133, 'dawn': 569, 'horizon': 561, 'unknown': 0}
METADATA = {'supplementary_git_commit': SOURCE_COMMIT,
            'supplementary_git_tree': SOURCE_TREE,
            'supplementary_estimator_version': ESTIMATOR,
            'supplementary_json_sha256': JSON_SHA,
            'supplementary_csv_sha256': CSV_SHA}


def ship_roles(data):
    ships = {r['ship_id'].lower(): r['ship_key'] for r in data['n01_coverage'] if r['ship_key']}
    require(len(ships) == 2, 'unexpected fleet')
    dawn = [v for k, v in ships.items() if 'dawn' in k]
    horizon = [v for k, v in ships.items() if 'horizon' in k]
    require(len(dawn) == len(horizon) == 1 and dawn != horizon, 'unresolved fleet identity')
    return {'director': sorted(ships.values()), 'dawn': dawn, 'horizon': horizon, 'unknown': []}


def accepted_supplementary(root):
    root = Path(root)
    raw = (root/'supplementary_manifest.json').read_bytes()
    require(digest(raw) == MANIFEST_SHA, 'not the accepted supplementary manifest')
    m = parse(raw)
    i = m['identity']
    original = parse(SCHEMA.read_bytes())
    require(all(i[k] == v for k, v in original['identity'].items()) and
            i['package_sha256'] == original['package_sha256'], 'wrong base import')
    require((i['supplementary_git_commit'], i['supplementary_git_tree'], i['estimator_version']) ==
            (SOURCE_COMMIT, SOURCE_TREE, ESTIMATOR), 'wrong supplementary source')
    entry = m['supplementary_exports'][NAME]
    require((entry['sha256'], entry['csv_sha256'], entry['row_count'], len(entry['columns'])) ==
            (JSON_SHA, CSV_SHA, 1133, 39), 'wrong supplementary inventory')
    validate(root, i)
    rows = parse((root/(NAME+'.json')).read_bytes())['rows']
    aggregates = [r for r in rows if r['row_kind'] == 'aggregate']
    require(len(aggregates) == 9 and len(rows)-len(aggregates) == 1124 and
            sum(r['status'] == 'supported_matched_population' for r in aggregates) == 6 and
            sum(r['ship_key'] is None for r in aggregates) == 3, 'wrong accepted aggregate inventory')
    require(Counter(r['ship_key'] for r in rows)[None] == 3, 'unexpected fleet diagnostics')
    return rows


def visible_rows(rows, role, roles):
    allowed = roles[role]
    result = [r for r in rows if r['ship_key'] in allowed or
              (role == 'director' and r['ship_key'] is None and r['row_kind'] == 'aggregate')]
    require(len(result) == ROLE_COUNTS[role], 'accepted role population mismatch')
    return result

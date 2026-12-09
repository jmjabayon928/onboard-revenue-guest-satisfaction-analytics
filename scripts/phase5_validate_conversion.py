"""Validate a separately proposed conversion artifact; never alter the original import."""
import argparse
import csv
from decimal import Decimal, InvalidOperation
import io
import math
from pathlib import Path
import re

from phase5_validate_import import SCHEMA, digest, parse, require

NAME = 'promotion_incremental_conversion'
CONTRACT = SCHEMA.with_name('conversion-extension.json')


def validate(root, identity):
    root = Path(root)
    schema = parse(CONTRACT.read_bytes())
    manifest = parse((root/'supplementary_manifest.json').read_bytes())
    require(manifest['schema_version']==1 and manifest['status']=='proposed_supplementary_validated',
            'not validated supplementary manifest')
    require(manifest['identity']==identity, 'supplementary identity mismatch')
    require(identity.get('estimator_version') == schema['estimator_version']
            and identity.get('uncertainty') == schema['uncertainty'], 'uncertainty provenance mismatch')
    require(set(manifest['supplementary_exports'])=={NAME}, 'unexpected supplementary exports')
    entry=manifest['supplementary_exports'][NAME]
    require(entry['file']==NAME+'.json' and entry['csv_file']==NAME+'.csv', 'invalid path')
    require({p.name for p in root.iterdir()}=={entry['file'],entry['csv_file'],'supplementary_manifest.json'},
            'unexpected supplementary directory contents')
    raw=(root/entry['file']).read_bytes()
    csv_raw=(root/entry['csv_file']).read_bytes()
    require(digest(raw)==entry['sha256'] and digest(csv_raw)==entry['csv_sha256'], 'supplementary hash mismatch')
    obj=parse(raw)
    require(set(obj)=={'identity','columns','rows'} and obj['identity']==identity, 'mixed supplementary identity')
    columns=list(schema['columns'])
    require(obj['columns']==entry['columns']==columns, 'supplementary schema mismatch')
    require(len(obj['rows'])==entry['row_count'] and obj['rows'], 'supplementary count mismatch')
    reader=csv.reader(io.StringIO(csv_raw.decode('utf-8'),newline=''),strict=True)
    require(next(reader,None)==columns, 'supplementary CSV header')
    keys=set()
    for row in obj['rows']:
        require(set(row)==set(columns), 'supplementary row schema')
        require(next(reader,None)==['' if row[c] is None else str(row[c]) for c in columns], 'supplementary parity')
        for col,kind in schema['columns'].items():
            value=row[col]
            if value is None:
                continue
            if kind=='integer':
                require(type(value) is int and value>=0, f'invalid integer {col}')
            elif kind=='number':
                require(type(value) in (float,int) and math.isfinite(value),f'invalid number {col}')
            elif kind=='decimal_text':
                try:
                    require(type(value) is str and Decimal(value).is_finite(),f'invalid decimal {col}')
                except InvalidOperation as exc:
                    raise ValueError(f'invalid decimal {col}') from exc
            else:
                require(type(value) is str,f'invalid text {col}')
        require(row['estimator_version']==identity['estimator_version'], 'mixed estimator version')
        require(row['scope_level'] in ('ship','fleet') and (row['ship_key'] is None)==(row['scope_level']=='fleet'), 'invalid scope')
        require(row['row_kind'] in ('aggregate','stratum') and (row['stratum_id'] is None)==(row['row_kind']=='aggregate'), 'invalid grain')
        require(row['row_kind']!='stratum' or row['ship_key'] is not None, 'fleet stratum forbidden')
        key=tuple(row[c] for c in ('scope_level','ship_key','promotion_key','campaign_key','row_kind','stratum_id'))
        require(key not in keys,'duplicate supplementary key')
        keys.add(key)
        reasons = parse(row['exclusion_reasons'].encode('utf-8'))
        require(isinstance(reasons, dict) and all(
            ':' in k and k.split(':',1)[0] in ('treatment','control') and type(v) is int and v >= 0
            for k,v in reasons.items()), 'invalid exclusion reasons')
        for arm in ('treatment','control'):
            n=row['eligible_'+arm]
            require(type(n) is int and n==row['supported_'+arm]+row['unsupported_'+arm],'invalid support population')
            require(row['observed_'+arm+'_conversions'] is not None and 0<=row['observed_'+arm+'_conversions']<=n,'invalid observed count')
            require(sum(v for k,v in reasons.items() if k.startswith(arm+':')) ==
                    row['unsupported_'+arm], 'exclusion counts do not reconcile')
            matched = row['matched_'+arm+'_conversions']
            require((matched is None and row['supported_'+arm] == 0) or
                    (type(matched) is int and 0 <= matched <= row['supported_'+arm]),
                    'invalid matched conversion count')
        supported = row['status'] == ('supported_matched_population' if row['row_kind']=='aggregate'
                                      else 'matched_stratum_diagnostic')
        require(row['status'] != ('matched_stratum_diagnostic' if row['row_kind']=='aggregate'
                                  else 'supported_matched_population'), 'status/grain mismatch')
        for col in ('incremental_conversion','incremental_conversion_count','treatment_probability','counterfactual_probability'):
            require((row[col] is not None)==supported,'unsupported estimate or missing supported estimate')
        if supported:
            require(all(Decimal(0)<=Decimal(row[c])<=Decimal(1) for c in ('treatment_probability','counterfactual_probability')),'invalid probability')
        for lo,hi in (('count_lower','count_upper'),('pp_lower','pp_upper')):
            interval=supported and row['row_kind']=='aggregate'
            require((row[lo] is not None)==interval and (row[hi] is not None)==interval,'invalid interval scope')
            if interval:
                require(row[lo]<=row[hi], 'unordered interval')
        if supported and row['row_kind']=='aggregate':
            n=row['supported_treatment']
            require(n > 0 and all(math.isclose(row[pp], 100*row[count]/n, rel_tol=1e-12, abs_tol=1e-12)
                                  for pp,count in [('pp_lower','count_lower'),('pp_upper','count_upper')]),
                    'inconsistent count/percentage point intervals')
            require((row['count_lower'] == row['count_upper']) ==
                    ('degenerate_bootstrap_not_proof_of_precision' in row['diagnostic_status']),
                    'degenerate uncertainty must be qualified')
    require(next(reader,None) is None,'extra supplementary CSV rows')
    return manifest


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('directory',type=Path)
    p.add_argument('--commit',required=True)
    p.add_argument('--tree',required=True)
    p.add_argument('--manifest-sha256',required=True,help='digest of independently accepted supplementary manifest')
    a=p.parse_args()
    raw=(a.directory/'supplementary_manifest.json').read_bytes()
    require(digest(raw)==a.manifest_sha256,'unaccepted supplementary manifest')
    orig=parse(SCHEMA.read_bytes())
    ident=parse(raw)['identity']
    require(all(ident[k]==v for k,v in orig['identity'].items()) and ident['package_sha256']==orig['package_sha256'],'stale base package')
    require(re.fullmatch('[a-f0-9]{40}',a.commit) and re.fullmatch('[a-f0-9]{40}',a.tree),'invalid source revision')
    require(ident['supplementary_git_commit']==a.commit and ident['supplementary_git_tree']==a.tree,'source revision mismatch')
    require(ident['schema_version']==1 and ident['estimator_version']==parse(CONTRACT.read_bytes())['estimator_version'],'unsupported extension version')
    sql=CONTRACT.parents[2]/'analysis/conversion_extension/opportunities.sql'
    require(ident['opportunities_sql_sha256']==digest(sql.read_bytes()),'SQL revision mismatch')
    validate(a.directory,ident)
    print('Supplementary import validated against accepted manifest; original 43 exports unchanged.')


if __name__=='__main__':
    main()

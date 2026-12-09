"""Generate M01/M02 expected DAX cases after supplementary interface acceptance.

The proposed table is not in Agent 5.1's current model. These queries are
explicitly pending integration; do not run against the original candidate.
"""
import argparse
import json
from pathlib import Path

from phase5_analytical_cases import row_query
from phase5_oracle import write_expected
from phase5_validate_conversion import validate, NAME
from phase5_validate_import import SCHEMA, digest, parse, require


def generate(root, out, accepted_manifest_sha):
    raw=(root/'supplementary_manifest.json').read_bytes()
    require(digest(raw)==accepted_manifest_sha,'supplementary manifest not accepted')
    manifest=parse(raw)
    base=parse(SCHEMA.read_bytes())
    require(all(manifest['identity'][k]==v for k,v in base['identity'].items()) and
            manifest['identity']['package_sha256']==base['package_sha256'],'wrong accepted input')
    validate(root,manifest['identity'])
    rows=parse((root/(NAME+'.json')).read_bytes())['rows']
    ships=sorted({r['ship_key'] for r in rows if r['ship_key'] is not None})
    require(len(ships)==2,'unexpected fleet')
    table='a_'+NAME
    for role,allowed in [('director',ships),('ship_1',ships[:1]),('ship_2',ships[1:]),('unknown',[])]:
        folder=out/role
        folder.mkdir(parents=True,exist_ok=False)
        expected=[]
        for i,row in enumerate(r for r in rows if r['row_kind']=='aggregate'):
            filters={k:[row[k]] for k in ('row_kind','scope_level','ship_key','promotion_key','campaign_key')}
            selected=ships if row['ship_key'] is None else [row['ship_key']]
            for metric in ('incremental_conversion','incremental_conversion_count'):
                for label,selection,extra in [('exact',selected,{}),('unsupported_date',selected,{'dim_date':{'date_key':['2025-01-01']}}),('incompatible_ship',ships[:1] if row['ship_key'] is None else [s for s in ships if s!=row['ship_key']],{})]:
                    case=f'{metric}_{i}_{label}'
                    value=row[metric] if label=='exact' and set(selected)<=set(allowed) else None
                    expected.append({'case_id':case,'metric_id':metric,'kind':'number','is_blank':str(value is None).lower(),'value':'' if value is None else str(value),'status':'expected'})
                    (folder/(case+'.dax')).write_text(row_query(case,metric,filters,table,'number',selection,extra),encoding='utf-8')
        write_expected(folder,expected)
    (out/'status.json').write_text(json.dumps({'status':'pending_semantic_model_integration','manifest_sha256':accepted_manifest_sha,'ships':ships},indent=2),encoding='utf-8')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('supplementary',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--accepted-manifest-sha256',required=True)
    a=p.parse_args()
    generate(a.supplementary,a.output,a.accepted_manifest_sha256)


if __name__=='__main__':
    main()

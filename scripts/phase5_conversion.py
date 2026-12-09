"""Run the supplementary conversion extension only against the accepted read-only target."""
import argparse
import csv
from decimal import Decimal
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile

from phase5_analytical_cases import load_import
from phase5_validate_import import SCHEMA, digest, parse, require

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from analysis.conversion_extension.estimator import UNCERTAINTY, VERSION, fit  # noqa: E402

SQL = ROOT / 'analysis/conversion_extension/opportunities.sql'
NAME = 'promotion_incremental_conversion'
CONTRACT = ROOT / 'powerbi/contracts/conversion-extension.json'

POPULATION = '''SELECT ship_key, promotion_key, campaign_key, arm,
 count(*) AS eligible_assigned, count(DISTINCT (instance_id,guest_key,sailing_key)) AS opportunities,
 count(*) FILTER (WHERE converted) AS converted,
 count(*) FILTER (WHERE converted IS NULL OR guest_key IS NULL OR sailing_key IS NULL
    OR instance_id IS NULL OR ship_key IS NULL OR arm IS NULL OR arm NOT IN ('control','treatment')) AS invalid
 FROM marts.fct_campaign_exposure GROUP BY 1,2,3,4'''


def exact_population(conn, data):
    expected = {(r['ship_key'], r['promotion_key'], r['campaign_key'], r['arm']):
                (r['eligible_assigned'], r['converted'])
                for r in data['promotion_campaign_funnel']}
    actual = {}
    for ship, promotion, campaign, arm, n, unique, y, invalid in conn.execute(POPULATION):
        require(n == unique and invalid == 0, 'duplicate or invalid opportunity')
        key = (ship, promotion, campaign, arm)
        require(key not in actual, 'duplicate population group')
        actual[key] = (n, y)
    require(expected == actual, 'accepted funnel populations differ from independent SQL')
    return actual


def source_rows(conn, promotion, campaign, ship=None):
    from psycopg.rows import dict_row
    with conn.cursor(name='phase5_conversion_stream', row_factory=dict_row) as cur:
        cur.itersize = 10000
        cur.execute(SQL.read_text(encoding='utf-8'), (promotion, campaign)*3)
        previous = None
        for row in cur:
            key = (row['instance_id'],row['guest_key'],row['sailing_key'])
            require(key != previous, 'join duplicated opportunity')
            previous = key
            if ship is None or row['ship_key'] == ship:
                yield row


def independent_strata(conn, promotion, campaign, ship):
    # Independent SQL aggregate of the qualified source population. SQL matching
    # cardinalities are checked against the Python estimator's diagnostic grain.
    body=SQL.read_text(encoding='utf-8').rsplit('ORDER BY e.instance_id',1)[0]
    sql=f"""WITH source AS ({body}), grouped AS (
       SELECT ship_key,itinerary_id,season_group,day_type,local_start_hour,weekday,
         assignment_unit,CASE WHEN assignment_unit='guest' THEN instance_id ELSE '' END AS instance_scope,
         arm,count(*) AS raw_n,count(*) FILTER(WHERE converted) AS raw_y,
         count(*) FILTER(WHERE evidence_status='eligible') AS n,
         count(*) FILTER(WHERE evidence_status='eligible' AND converted) AS y,
         count(DISTINCT sailing_key) FILTER(WHERE evidence_status='eligible') AS sailings
       FROM source WHERE (%s::text IS NULL OR ship_key=%s::text)
       GROUP BY 1,2,3,4,5,6,7,8,9)
       SELECT * FROM grouped"""
    result={}
    for row in conn.execute(sql,(promotion,campaign)*3+(ship,ship)):
        key=json.dumps(tuple(row[:8]),separators=(',', ':'))
        arm=row[8]
        require(arm in ('treatment','control'),'invalid stratum arm')
        entry=result.setdefault(key,{})
        require(arm not in entry,'duplicate SQL stratum arm')
        entry[arm]=tuple(row[9:])
    return result


def reconcile_strata(diagnostics, sql_groups):
    require({r['stratum_id'] for r in diagnostics}==set(sql_groups),'SQL stratum inventory mismatch')
    for r in diagnostics:
        group=sql_groups[r['stratum_id']]
        t=group.get('treatment',(0,0,0,0,0))
        c=group.get('control',(0,0,0,0,0))
        supported=t[2]>0 and c[2]>0 and (c[2]>=2 if r['assignment_unit']=='guest' else c[4]>=2)
        for arm,v in [('treatment',t),('control',c)]:
            require(r['eligible_'+arm]==v[0] and r['observed_'+arm+'_conversions']==v[1],
                    'SQL raw stratum count mismatch')
            require(r['supported_'+arm]==(v[2] if supported else 0),'SQL supported stratum mismatch')
            require(r['unsupported_'+arm]==v[0]-r['supported_'+arm],'SQL unsupported stratum mismatch')
            if supported:
                require(r['matched_'+arm+'_conversions']==v[3],'SQL matched conversion mismatch')
    return len(sql_groups)


def reconcile_rows(aggregate, diagnostics, expected, *, promotion, campaign, ship):
    """Independent population and weighted-effect reconstruction, no model/DAX input."""
    for arm in ('treatment', 'control'):
        values = [v for (s, p, c, a), v in expected.items()
                  if p == promotion and c == campaign and a == arm and (ship is None or s == ship)]
        require(sum(v[0] for v in values) == aggregate['eligible_' + arm], 'population count mismatch')
        require(sum(v[1] for v in values) == aggregate['observed_' + arm + '_conversions'],
                'conversion count mismatch')
        for label in ('eligible_', 'supported_', 'unsupported_'):
            require(sum(r[label+arm] for r in diagnostics) == aggregate[label+arm],
                    'stratum coverage mismatch')
        require(aggregate['eligible_'+arm] == aggregate['supported_'+arm] +
                aggregate['unsupported_'+arm], 'population coverage mismatch')
    if aggregate['status'] == 'supported_matched_population':
        matched = [r for r in diagnostics if r['status'] == 'matched_stratum_diagnostic']
        # Recompute from integer totals, not estimator point estimates.
        delta = sum((Decimal(r['matched_treatment_conversions']) -
                     Decimal(r['supported_treatment'])*r['matched_control_conversions']/r['supported_control']
                     for r in matched), Decimal(0))
        n = sum(r['supported_treatment'] for r in matched)
        require(n == aggregate['supported_treatment'], 'matched denominator mismatch')
        require(abs(delta - Decimal(aggregate['incremental_conversion_count'])) <= Decimal('1e-18'),
                'weighted incremental count mismatch')
        require(abs(100*delta/n - Decimal(aggregate['incremental_conversion'])) <= Decimal('1e-18'),
                'weighted percentage points mismatch')
    else:
        require(all(aggregate[k] is None for k in ('incremental_conversion',
                'incremental_conversion_count','count_lower','count_upper','pp_lower','pp_upper')),
                'unsupported result must remain null')



def identity(context, original):
    for k in ('environment','run_id','build_id','cutoff','manifest_sha256',
              'warehouse_git_commit','warehouse_git_tree'):
        require(context.metadata[k] == original[k], 'warehouse receipt differs: '+k)
    require(context.notebook_git_clean, 'supplementary source checkout not clean')
    return {**original, 'supplementary_git_commit': context.notebook_git_commit,
            'supplementary_git_tree': context.notebook_git_tree,
            'estimator_version': VERSION, 'schema_version': 1,
            'uncertainty': UNCERTAINTY,
            'package_sha256': parse(SCHEMA.read_bytes())['package_sha256'],
            'opportunities_sql_sha256': digest(SQL.read_bytes())}


def publish(out, rows, ident):
    """Atomic new supplementary directory; original import folder untouched."""
    spec = parse(CONTRACT.read_bytes())
    columns = list(spec['columns'])
    require(not out.exists(), 'supplementary directory already exists')
    out.parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix='.conversion-', dir=out.parent))
    try:
        require(all(set(r) == set(columns) for r in rows), 'supplementary schema mismatch')
        obj = {'identity':ident,'columns':columns,'rows':rows}
        jp = stage/(NAME+'.json')
        cp = stage/(NAME+'.csv')
        jp.write_text(json.dumps(obj, indent=2, allow_nan=False)+'\n', encoding='utf-8')
        with cp.open('w', encoding='utf-8', newline='') as f:
            w=csv.DictWriter(f,fieldnames=columns)
            w.writeheader()
            w.writerows(rows)
        manifest={'schema_version':1,'status':'proposed_supplementary_validated',
                  'identity':ident,'supplementary_exports':{NAME:{'file':jp.name,
                  'csv_file':cp.name,'sha256':digest(jp.read_bytes()),
                  'csv_sha256':digest(cp.read_bytes()),'row_count':len(rows),'columns':columns}}}
        (stage/'supplementary_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
        from phase5_validate_conversion import validate
        validate(stage, ident)
        require(not out.exists(), 'supplementary output exists')
        os.rename(stage,out)
    finally:
        if stage.exists():
            shutil.rmtree(stage)
    return manifest


def main():
    from analysis.common import load_context, _connect, _check
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('validated_import',type=Path)
    p.add_argument('output',type=Path)
    a=p.parse_args()
    data=load_import(a.validated_import)
    original=parse(SCHEMA.read_bytes())['identity']
    context=load_context()
    ident=identity(context,original)
    require(context.environment == 'release-full','wrong environment')
    require(not a.output.resolve().is_relative_to(ROOT), 'output must be external')
    require(not a.output.resolve().is_relative_to(a.validated_import.resolve()), 'do not alter original import')
    rows=[]
    with _connect(context) as conn:
        conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        _check(conn,context)
        expected=exact_population(conn,data)
        # Compare accepted instance inventory directly, including unsupported retail.
        accepted={r['instance_id']:(r['promotion_key'],r['campaign_key'],r['ship_key'],
                  r['sailing_key'],r['comparison_status']) for r in data['promotion_instance_support']}
        actual={r[0]:tuple(r[1:]) for r in conn.execute('''SELECT instance_id,promotion_key,
            campaign_key,ship_key,sailing_key,comparison_status
            FROM marts.mart_promotion_comparison_status''')}
        require(accepted==actual,'instance support differs from accepted receipt')
        scopes=[r for r in data['promotion_evaluation'] if r['component_type']=='full_scope']
        for scope in scopes:
            promotion,campaign,ship=scope['promotion_key'],scope['campaign_key'],scope['ship_key']
            agg,diag=fit(lambda:source_rows(conn,promotion,campaign,ship),accepted_scope=scope)
            reconcile_rows(agg,diag,expected,promotion=promotion,campaign=campaign,ship=ship)
            reconcile_strata(diag,independent_strata(conn,promotion,campaign,ship))
            # Fleet and ship diagnostics would duplicate strata. Keep ship strata only;
            # fleet aggregate is fitted directly from both ships, including dependence.
            selected=[agg]+(diag if ship is not None else [])
            for row in selected:
                rows.append({**row,'ship_key':ship,'scope_level':scope['scope_level'],
                             'promotion_key':promotion,'campaign_key':campaign,
                             'offer_name':scope['offer_name'],
                             'estimator_version':VERSION,
                             'accepted_unsupported_treatment_instances':scope['unsupported_treatment_instances'],
                             'accepted_balance_smd':float(scope['max_abs_eligible_size_smd']) if scope['max_abs_eligible_size_smd'] is not None else None})
    manifest=publish(a.output,rows,ident)
    print(json.dumps(manifest,indent=2))
    print('SQL population and artifact arithmetic checks passed; supplementary interface proposed only.')


if __name__=='__main__':
    main()

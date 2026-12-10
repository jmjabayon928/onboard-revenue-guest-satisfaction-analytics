"""Regression cases for ship selection, readout inventory and RLS group completeness."""
from pathlib import Path
import sys

import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'scripts'))
from phase5_analytical_cases import row_query, filter_expression  # noqa: E402
from phase5_readout_cases import MAP, generate  # noqa: E402
from phase5_validate_import import parse  # noqa: E402
from phase5_rls_compare import read, check_role, TOTAL, NULL, GLOBAL, INV  # noqa: E402


def test_ship_and_typed_selector():
    q=row_query('a','analytical_point_estimate',{'ship_key':['s'],'flag':[True],'score':[4.0]},
                'a_promotion_measurement','number',['s'])
    assert "TREATAS({\"s\"}, 'dim_ship'[ship_key])" in q
    assert "TREATAS({TRUE()}, 'a_promotion_measurement'[flag])" in q
    assert 'TREATAS({4.0}' in q
    assert 'BLANK()' in filter_expression('a_table',{'ship_key':[None]})


def test_readout_inventory():
    m=parse(MAP.read_bytes())['measures']
    assert len(m)==445 and len({s['table'] for s in m.values()})==43
    assert m['analytical_status']['column']=='status'
    assert m['analytical_lower']['column']=='lower'
    assert all(s['column'] not in s['grain_selector'] for s in m.values()
               if s['column'] not in ('outcome','horizon','recommendation_score'))


def test_scope_negative_and_ambiguous_cases(tmp_path):
    data={'n01_coverage':[{'ship_key':'s1'},{'ship_key':'s2'}], 'demo':[
        {'ship_key':None,'metric':'m','value':2}, {'ship_key':'s1','metric':'m','value':1},
        {'ship_key':'s2','metric':'m','value':0}, {'ship_key':'s1','metric':'n','value':None}]}
    mapping={'demo__value':{'table':'a_demo','column':'value','grain_selector':['ship_key','metric'],'kind':'number'}}
    out=tmp_path/'manager'
    assert generate(data,mapping,out,allowed=['s1'],role='manager')>0
    import csv
    r={x['case_id']:x for x in csv.DictReader((out/'expected.csv').open())}
    assert r['manager_a_demo_fleet_value']['is_blank']=='true'
    assert r['manager_a_demo_s1_value']['value']=='1'
    assert r['manager_a_demo_s2_value']['is_blank']=='true'
    assert r['manager_a_demo_s1_null']['is_blank']=='true'
    assert r['manager_a_demo_ambiguous']['is_blank']=='true'


def test_85_table_inventory():
    inv=parse(INV.read_bytes())
    assert len(inv['tables'])==85 and len(inv['ship_bearing'])==62
    assert set(inv['technical'])=={'_Measures','_ImportMetadata'}


def test_rls_missing_total_and_unauthorized_group(tmp_path):
    inv={'tables':['fact','global','_Measures'],'ship_bearing':['fact'],
         'technical':{'_Measures':{'authorized':1,'unknown':0}}}
    reference={('fact','s1'):3,('fact','s2'):4,('fact',NULL):1,('fact',TOTAL):8,
               ('global',GLOBAL):2,('global',TOTAL):2,('_Measures',TOTAL):1}
    actual={('fact','s1'):3,('fact',TOTAL):3,('global',GLOBAL):2,('global',TOTAL):2,('_Measures',TOTAL):1}
    assert check_role(reference,actual,['s1'],['s1','s2'],inv,shared_product_count=0)==3
    with pytest.raises(ValueError):
        check_role(reference,{**actual,('fact',NULL):1},['s1'],['s1','s2'],inv,shared_product_count=0)
    p=tmp_path/'rls.csv'
    p.write_text('table_name,ship_key,row_count\nfact,<ALL_ROWS>,0\nglobal,<ALL_ROWS>,0\nglobal,<NO_SHIP_COLUMN>,0\n')
    with pytest.raises(ValueError,match='missing explicit'):
        read(p,inv)

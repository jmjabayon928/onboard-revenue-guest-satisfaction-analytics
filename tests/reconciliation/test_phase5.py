import copy
import csv
import io
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'scripts'))
from phase5_validate_import import check_pair, parse, validate, SCHEMA  # noqa: E402
from phase5_compare import compare_value, compare  # noqa: E402
from phase5_oracle import MEASURES, ratio, dax_query, ANALYTICAL  # noqa: E402
from phase5_compare_import import compare_table  # noqa: E402


@pytest.fixture
def pair():
    ident={'run_id':'synthetic-test','notebook_git_clean':True}
    spec={'columns':{'value':'int','status':'str','run_id':'str','notebook_git_clean':'bool'},'row_count':2}
    obj={'identity':ident,'columns':list(spec['columns']),'rows':[
        {'value':0,'status':'observed',**ident},{'value':None,'status':'unsupported',**ident}]}
    return obj,spec,ident


def encode(obj):
    buffer=io.StringIO(newline='')
    w=csv.DictWriter(buffer,fieldnames=obj['columns'])
    w.writeheader()
    w.writerows(obj['rows'])
    return json.dumps(obj).encode(),buffer.getvalue().encode()


def test_pair_zero_and_null(pair):
    obj,spec,ident=pair
    assert check_pair(*encode(obj),spec,ident)==2


@pytest.mark.parametrize('change',['identity','row_identity','missing','unexpected','column_order','count','wrong_type','bool_as_int','duplicate_json','csv_parity','csv_missing','csv_extra','nonfinite'])
def test_reject_pair_mutation(pair,change):
    obj,spec,ident=copy.deepcopy(pair)
    raw,csv_raw=encode(obj)
    if change=='identity':
        obj['identity']['run_id']='stale'
        raw=json.dumps(obj).encode()
    elif change=='row_identity':
        obj['rows'][0]['run_id']='mixed'
        raw=json.dumps(obj).encode()
    elif change=='missing':
        del obj['rows'][0]['status']
        raw=json.dumps(obj).encode()
    elif change=='unexpected':
        obj['rows'][0]['extra']='x'
        raw=json.dumps(obj).encode()
    elif change=='column_order':
        obj['columns'].reverse()
        raw=json.dumps(obj).encode()
    elif change=='count':
        obj['rows'].pop()
        raw=json.dumps(obj).encode()
    elif change=='wrong_type':
        obj['rows'][0]['value']='0'
        raw=json.dumps(obj).encode()
    elif change=='bool_as_int':
        obj['rows'][0]['notebook_git_clean']=1
        raw=json.dumps(obj).encode()
    elif change=='duplicate_json':
        raw=raw.replace(b'"value": 0',b'"value": 0, "value": 0',1)
    elif change=='csv_parity':
        csv_raw=csv_raw.replace(b'observed',b'fabricated')
    elif change=='csv_missing':
        csv_raw=csv_raw.splitlines(keepends=True)[0]
    elif change=='csv_extra':
        csv_raw+=b'0,observed,synthetic-test,True\r\n'
    elif change=='nonfinite':
        raw=raw.replace(b'"value": 0',b'"value": NaN',1)
    with pytest.raises(ValueError):
        check_pair(raw,csv_raw,spec,ident)


def test_unaccepted_archive(tmp_path):
    p=tmp_path/'bad.zip'
    p.write_bytes(b'not an accepted package')
    with pytest.raises(ValueError,match='unaccepted ZIP'):
        validate(p,parse(SCHEMA.read_bytes()),tmp_path/'out')
    assert not (tmp_path/'out').exists()


@pytest.mark.parametrize('kind,eb,e,ab,a,ok',[
    ('money',False,'1.23',False,'1.2300',True),('money',False,'1.23',False,'1.24',False),
    ('money',False,'1.234',False,'1.234',False),('count',False,'10',False,'10.0',True),
    ('count',False,'10',False,'10.01',False),('number',False,'1',False,'1.00009',True),
    ('number',False,'1',False,'1.00011',False),('number',False,'0',False,'0.000000009',True),
    ('number',False,'0',False,'0.000000011',False),('count',True,'',False,'0',False),
    ('number',False,'0',True,'',False),('number',True,'',True,'',True),
    ('number',True,'',True,'0',False),('number',False,'1',False,'NaN',False),
    ('text',False,'unsupported',False,'supported',False)])
def test_tolerance(kind,eb,e,ab,a,ok):
    assert compare_value(kind,eb,e,ab,a)==ok


def test_missing_case_fails(tmp_path):
    p=tmp_path/'expected.csv'
    p.write_text('case_id,metric_id,kind,is_blank,value,status\nfleet,pcd,count,false,2,expected\n')
    assert compare(p,[])[0]['status']=='missing_actual'


def test_duplicate_case_rejected(tmp_path):
    p=tmp_path/'expected.csv'
    p.write_text('case_id,metric_id,kind,is_blank,value,status\nfleet,pcd,count,false,2,expected\n')
    q=tmp_path/'actual.csv'
    q.write_text('case_id,metric_id,is_blank,value\nfleet,pcd,false,2\nfleet,pcd,false,2\n')
    with pytest.raises(ValueError,match='duplicate'):
        compare(p,[q])


def test_weighted_and_undefined():
    assert ratio(100+300,10+100)==ratio(400,110)
    assert ratio(400,110)!=(ratio(100,10)+ratio(300,100))/2
    assert ratio(0,10)==0 and ratio(0,0) is None and ratio(10,-1) is None


def test_dax_queries_reference_measures_and_context():
    assert len(MEASURES)==len(set(MEASURES))==68
    q=dax_query('product',{'product':['a"b']},['revenue_per_pcd','net_revenue'])
    assert "'_Measures'[revenue_per_pcd]" in q and "'dim_product'[product_key]" in q
    assert '"a""b"' in q and 'ISBLANK' in q
    assert len(ANALYTICAL)==15


def test_raw_import_comparison_null_and_exact():
    spec={'columns':{'ship_key':'str','pcd':'int','net_revenue':'str','revenue_per_pcd':'str'}}
    e=[{'ship_key':None,'pcd':0,'net_revenue':'0.00','revenue_per_pcd':None},
       {'ship_key':'x','pcd':2,'net_revenue':'1.01','revenue_per_pcd':'0.505'}]
    a=[{**{k:'' if v is None else str(v) for k,v in r.items()},**{'__blank_'+k:str(v is None) for k,v in r.items()}} for r in reversed(e)]
    assert compare_table('forecast_history',e,a,spec)==2
    a[0]['net_revenue']='1.02'
    with pytest.raises(ValueError):
        compare_table('forecast_history',e,a,spec)

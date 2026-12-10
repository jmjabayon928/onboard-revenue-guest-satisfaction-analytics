"""Final-model verification fixtures, no estimator or warehouse execution."""
import csv
from decimal import Decimal
from pathlib import Path
import sys

import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'scripts'))
from phase5_analytical_cases import cannibalisation_value  # noqa: E402
from phase5_compare_supplementary import compare_rows  # noqa: E402
from phase5_conversion_cases import generate_cases, SUPPORT, POINTS  # noqa: E402
from phase5_desktop_identity import normalize_dax  # noqa: E402
from phase5_final_contract import METADATA, TABLE  # noqa: E402
from phase5_native_batches import extract, wrap  # noqa: E402
from phase5_oracle import Oracle, period, dax_query, kind  # noqa: E402
from phase5_selector_cases import INVALID  # noqa: E402
from phase5_validate_conversion import CONTRACT  # noqa: E402
from phase5_validate_import import parse  # noqa: E402

ROLES={'director':['s1','s2'],'dawn':['s1'],'horizon':['s2'],'unknown':[]}


def supplementary_fixture():
    columns=parse(CONTRACT.read_bytes())['columns']
    rows=[]
    for ship in (None,'s1','s2'):
        for i in range(3):
            row={c: (1 if k=='integer' else 0.5 if k=='number' else '-1.25' if k=='decimal_text' else 'label')
                 for c,k in columns.items()}
            row.update(row_kind='aggregate',stratum_id=None,ship_key=ship,
                       scope_level='fleet' if ship is None else 'ship',promotion_key=f'p{i}',campaign_key=f'c{i}',
                       status='supported_matched_population' if i<2 else 'accepted_scope_unsupported')
            if i==2:
                for c in (*POINTS,'pp_lower','pp_upper','count_lower','count_upper','treatment_probability','counterfactual_probability'):
                    row[c]=None
            rows.append(row)
    return rows


def test_conversion_all_32_readouts_and_roles(tmp_path):
    data=supplementary_fixture()
    counts=generate_cases(data,ROLES,tmp_path/'cases')
    assert len(SUPPORT)==30 and len(INVALID)==44
    assert set(counts)==set(ROLES) and set(counts.values())=={900}
    for role in ROLES:
        folder=tmp_path/'cases'/role
        assert len(extract(folder))==900
        with (folder/'expected.csv').open() as f:
            records={(r['case_id'],r['metric_id']):r for r in csv.DictReader(f)}
        assert records['conversion_0_exact','incremental_conversion']['is_blank']==('false' if role=='director' else 'true')
        assert records['conversion_2_exact','incremental_conversion']['is_blank']=='true'
        assert records['conversion_raw_pp_lower','incremental_conversion']['is_blank']=='true'
        assert records['conversion_3_exact','incremental_conversion_count']['value']==('-1.25' if role in ('director','dawn') else '')
        assert all(r['is_blank']=='true' for (case,_),r in records.items() if case=='conversion_stratum')


def test_supplementary_raw_exact_and_tolerance():
    columns=parse(CONTRACT.read_bytes())['columns']
    expected=supplementary_fixture()[:2]
    actual=[{**{k:'' if v is None else str(v) for k,v in row.items()},
             **{'__blank_'+k:str(v is None) for k,v in row.items()}} for row in expected]
    assert len(columns)==39 and compare_rows(expected,actual,columns)==2
    actual[0]['incremental_conversion']='-1.25001'
    assert compare_rows(expected,actual,columns)==2
    actual[0]['eligible_treatment']='2'
    with pytest.raises(ValueError):
        compare_rows(expected,actual,columns)
    actual[0]['eligible_treatment']='1'
    with pytest.raises(ValueError):
        compare_rows(expected,actual+actual[:1],columns)


def test_supplementary_provenance_and_expression_identity():
    q=wrap(['ROW("case_id","c","metric_id","m","is_blank",TRUE(),"value","")'])
    assert all(f'[{k}]' in q and f'native_{k}' in q for k in METADATA)
    assert normalize_dax('IF ( 1 = 1, "a b", BLANK() )')==normalize_dax('IF(1=1,"a b",BLANK())')
    assert normalize_dax('"a b"')!=normalize_dax('"ab"')
    assert TABLE=='a_promotion_incremental_conversion'


@pytest.mark.parametrize('days,eligible,apcd,expected',[(0,0,0,'no_operational_rows'),(1,0,0,'debark_only'),(3,2,240,'operational_rows_present')])
def test_operational_coverage(days,eligible,apcd,expected):
    o=Oracle(None,'2026-01-30')
    responses=iter([(0,),(apcd,days,eligible)])
    o.one=lambda *args: next(responses)
    r=o.yields({},Decimal(0))
    assert r['operational_day_coverage_status']==expected and r['apcd']==apcd
    if not eligible:
        assert r['occupancy_pct'] is None and r['revenue_per_apcd'] is None
    assert kind('operational_day_coverage_status')=='text'
    assert "FORMAT('_Measures'[operational_day_coverage_status]" not in dax_query('c',{},['operational_day_coverage_status'])


@pytest.mark.parametrize('start,end,valid',[('2024-02-01','2024-02-29',True),('2025-08-03','2025-08-16',True),('2024-02-20','2024-02-29',False)])
def test_yoy_calendar_mapping(start,end,valid):
    o=Oracle(None,'2026-01-30')
    o.one=lambda sql,args: (len(args[-1]),)
    o.finance=lambda ctx: ({'net_revenue':Decimal(100)},0)
    got=o.yoy({'service':period(start,end)},Decimal(125))
    assert got==(Decimal('.25') if valid else None)
    if valid:
        o.one=lambda *args: (0,)
        assert o.yoy({'service':period(start,end)},Decimal(125)) is None


def test_incompatible_product_sailing_independent_of_transaction_activity():
    o=Oracle(None,'2026-01-30')
    records=iter([[('s1',)],[('s1',),('s2',)],[('s2','r')]])
    o.query=lambda *args:next(records)
    assert not o.commercial_compatible({'sailing':['a'],'product':['p']})
    records=iter([[('s1',)],[('s1',),('s2',)],[('s1','r')]])
    o.query=lambda *args:next(records)
    assert o.commercial_compatible({'sailing':['a'],'product':['p']})


def test_cannibalisation_measured_zero_not_applicable_and_incomplete():
    full={'status':'supported'}
    a={'component_type':'adjacent','status':'supported','counterfactual_net_revenue':'10.00','observed_net_revenue':'10.00'}
    b={'component_type':'affected_venue','status':'not_applicable','counterfactual_net_revenue':None,'observed_net_revenue':None}
    assert cannibalisation_value(full,[a,b])==Decimal(0)
    assert cannibalisation_value(full,[{**a,'status':'not_applicable'},b]) is None
    assert cannibalisation_value(full,[a,{**b,'status':'unsupported'}]) is None
    assert cannibalisation_value(full,[a]) is None
    assert cannibalisation_value(full,[{**a,'observed_net_revenue':'12.50'},b])==Decimal('-2.50')

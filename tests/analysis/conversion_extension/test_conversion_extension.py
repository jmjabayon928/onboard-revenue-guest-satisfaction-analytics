"""Synthetic opportunity, matching, uncertainty and artifact regression tests."""
from decimal import Decimal
import json
from pathlib import Path
import sys

import pytest

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/'scripts'))
from analysis.conversion_extension.estimator import fit, VERSION  # noqa: E402
from phase5_conversion import exact_population, publish, reconcile_rows, reconcile_strata  # noqa: E402
from phase5_validate_conversion import validate  # noqa: E402

SCOPE={'status':'supported','causal_interpretation_status':'placebo_failure_requires_review'}


def rows(arm,outcomes,*,ship='ship-a',day='sea',unit='sailing',instance=None,status='eligible'):
    result=[]
    for i,y in enumerate(outcomes):
        ins=instance or f'{ship}-{day}-{arm}-{i}'
        sailing=f'{ship}-{day}-{arm}-{i}' if unit!='guest' else f'{ship}-{day}-sailing'
        result.append(dict(instance_id=ins,guest_key=f'{arm}-{i}',sailing_key=sailing,
            ship_key=ship,arm=arm,assignment_unit_id=f'{arm}-{i}',assignment_unit=unit,
            converted=y,itinerary_id='itinerary',season_group='high',day_type=day,
            weekday=2,local_start_hour=16,evidence_status=status))
    return result


def evaluate(data,scope=SCOPE,**kwargs):
    return fit(lambda:iter(data),accepted_scope=scope,minimum_cluster_sailings=2,
               minimum_guest_sailings=1,minimum_guest=2,**kwargs)


def base():
    return rows('treatment',[True,False,False])+rows('control',[True,True,False])


def test_negative_fractional_and_qualification():
    a,d=evaluate(rows('treatment',[True,False])+rows('control',[True,True,False]))
    assert Decimal(a['incremental_conversion_count'])==Decimal(1)-Decimal(4)/3
    assert Decimal(a['incremental_conversion'])<0
    assert a['count_lower']<=float(a['incremental_conversion_count'])<=a['count_upper']
    assert a['causal_interpretation_status']=='placebo_failure_requires_review'
    assert d[0]['count_lower'] is None and d[0]['row_kind']=='stratum'


@pytest.mark.parametrize('outcomes',[[False,False],[True,True],[True,False]])
def test_null_effect_and_zero_conversion(outcomes):
    a,_=evaluate(rows('treatment',outcomes)+rows('control',outcomes))
    assert Decimal(a['incremental_conversion_count'])==0
    assert Decimal(a['incremental_conversion'])==0
    assert a['status']=='supported_matched_population'


def test_population_weighting_and_stratum_alignment():
    data=rows('treatment',[True]*8)+rows('control',[False,False])
    data+=rows('treatment',[False,False],day='port')+rows('control',[True,True],day='port')
    a,d=evaluate(data)
    assert Decimal(a['incremental_conversion_count'])==6
    assert Decimal(a['incremental_conversion'])==60  # not average +100/-100
    assert len(d)==2 and a['supported_treatment']==10
    assert a['count_upper']>a['count_lower']  # between-stratum variability retained


def test_unmatched_treatment_not_naive_arm_subtraction():
    data=base()+rows('treatment',[True,True],day='port')
    a,_=evaluate(data)
    assert a['eligible_treatment']==5 and a['supported_treatment']==3
    assert a['unsupported_treatment']==2
    assert 'no_matched_stratum' in a['exclusion_reasons']


def test_missing_window_never_counted_as_zero():
    data=base()+rows('treatment',[False,False],day='port',status='incomplete_window_attribution')
    a,_=evaluate(data)
    assert a['eligible_treatment']==5 and a['supported_treatment']==3
    assert a['unsupported_treatment']==2
    assert Decimal(a['incremental_conversion_count'])==-1


def test_insufficient_independent_clusters():
    a,_=fit(lambda:iter(base()),accepted_scope=SCOPE)
    assert a['status']=='insufficient_independent_clusters'
    assert a['incremental_conversion'] is None and a['count_lower'] is None


def test_retail_unsupported_even_with_apparent_comparator():
    a,_=evaluate(base(),{'status':'warehouse_scope_unsupported','causal_interpretation_status':'outside'})
    assert a['status']=='accepted_scope_unsupported'
    assert a['incremental_conversion_count'] is None


def test_guest_assignment_match_within_instance_and_repeated_guest():
    a=rows('treatment',[True,False],unit='guest',instance='i')
    b=rows('control',[False,False],unit='guest',instance='i')
    # Same stable guest appears in another independent sailing/instance.
    second=[{**r,'instance_id':'j','sailing_key':'second'} for r in a+b]
    estimate,_=evaluate(a+b+second)
    assert estimate['treatment_guest_clusters']==2
    assert estimate['treatment_sailing_clusters']==2
    assert Decimal(estimate['incremental_conversion_count'])==2


def test_guest_control_in_another_instance_does_not_match():
    a,_=evaluate(rows('treatment',[True,False],unit='guest',instance='i')+
                 rows('control',[False,False],unit='guest',instance='j'))
    assert a['status']=='no_matched_strata' and a['incremental_conversion'] is None


@pytest.mark.parametrize('change', [{'arm':'bad'}, {'converted':None}, {'evidence_status':'invalid_identity_or_assignment'}])
def test_invalid_assignment_or_outcome_fails(change):
    data=base(); data[0].update(change)
    with pytest.raises(ValueError):
        evaluate(data)


def test_does_not_condition_on_exposure_redemption_or_receipts():
    original=base()
    noisy=[{**r,'exposed':False,'redeemed':False,'receipt_count':99,
            'exposure_events':3,'redemption_events':5} for r in original]
    assert evaluate(original)==evaluate(noisy)
    sql=(ROOT/'analysis/conversion_extension/opportunities.sql').read_text()
    assert 'e.converted' in sql and 'WHERE converted' not in sql
    assert 'JOIN marts.fct_transaction_line' not in sql


class FakeConnection:
    def __init__(self,records):
        self.records=records
    def execute(self,query):
        assert 'count(DISTINCT (instance_id,guest_key,sailing_key))' in query
        return self.records


def test_sql_opportunity_identity_and_exact_funnel():
    data={'promotion_campaign_funnel':[dict(ship_key='s',promotion_key='p',campaign_key='c',
                                           arm='treatment',eligible_assigned=3,converted=1)]}
    assert exact_population(FakeConnection([('s','p','c','treatment',3,3,1,0)]),data)=={('s','p','c','treatment'):(3,1)}
    with pytest.raises(ValueError,match='duplicate'):
        exact_population(FakeConnection([('s','p','c','treatment',3,2,1,0)]),data)
    with pytest.raises(ValueError,match='differ'):
        exact_population(FakeConnection([('s','p','c','treatment',3,3,2,0)]),data)


def test_independent_sql_stratum_reconciliation():
    a,d=evaluate(base())
    expected={('ship-a','p','c','treatment'):(3,1),('ship-a','p','c','control'):(3,2)}
    reconcile_rows(a,d,expected,promotion='p',campaign='c',ship='ship-a')
    assert reconcile_strata(d,{d[0]['stratum_id']:{'treatment':(3,1,3,1,3),'control':(3,2,3,2,3)}})==1
    with pytest.raises(ValueError):
        reconcile_strata(d,{d[0]['stratum_id']:{'treatment':(3,2,3,1,3),'control':(3,2,3,2,3)}})
    with pytest.raises(ValueError):
        reconcile_rows({**a,'incremental_conversion_count':'99'},d,expected,promotion='p',campaign='c',ship='ship-a')


@pytest.fixture
def artifact(tmp_path):
    a,d=evaluate(base())
    records=[{**r,'ship_key':'ship-a','scope_level':'ship','promotion_key':'p','campaign_key':'c',
              'offer_name':'synthetic','estimator_version':VERSION,
              'accepted_unsupported_treatment_instances':0,'accepted_balance_smd':0.0} for r in [a,*d]]
    ident={'estimator_version':VERSION,'fixture':'synthetic'}
    root=tmp_path/'supplementary'
    publish(root,records,ident)
    return root,ident,records


def test_supplementary_pair_and_no_overwrite(artifact):
    root,ident,records=artifact
    assert validate(root,ident)['supplementary_exports']['promotion_incremental_conversion']['row_count']==2
    with pytest.raises(ValueError,match='exists'):
        publish(root,records,ident)


@pytest.mark.parametrize('change',['hash','identity','extra','path','count','parity'])
def test_supplementary_invalid(artifact,change):
    root,ident,_=artifact
    p=root/'supplementary_manifest.json'; m=json.loads(p.read_text())
    entry=m['supplementary_exports']['promotion_incremental_conversion']
    if change=='hash':entry['sha256']='0'*64
    elif change=='identity':m['identity']['fixture']='stale'
    elif change=='extra':(root/'unexpected.json').write_text('{}')
    elif change=='path':entry['file']='../file.json'
    elif change=='count':entry['row_count']+=1
    elif change=='parity':
        import hashlib
        c=root/entry['csv_file']; c.write_bytes(c.read_bytes().replace(b'synthetic',b'wrong'))
        entry['csv_sha256']=hashlib.sha256(c.read_bytes()).hexdigest()
    p.write_text(json.dumps(m))
    with pytest.raises(ValueError):validate(root,ident)

"""Fixture-only validation of native batch planning and fail-closed CSV evidence."""
import csv
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'scripts'))
from phase5_native_batches import plan, verify  # noqa: E402
from phase5_analytical_cases import row_query  # noqa: E402
from phase5_oracle import write_expected  # noqa: E402


def fixture(tmp_path):
    generated=tmp_path/'generated'
    generated.mkdir()
    rows=[]
    for i in range(65):
        case=f'case{i}'
        rows.append({'case_id':case,'metric_id':'nps','kind':'number',
                     'is_blank':'true','value':'','status':'expected'})
        (generated/f'{case}.dax').write_text(row_query(case,'nps',{},'dim_ship','number'))
    write_expected(generated,rows)
    folder=tmp_path/'batches'
    manifest=plan(generated,folder,'unknown',[],{'build_id':'b','manifest_sha256':'m',
                  'package_sha256':'p'},commit='a'*40,tree='b'*40,pbip='fixture')
    actual=tmp_path/'actual'
    actual.mkdir()
    for name,batch in manifest['batches'].items():
        with (actual/(name+'.csv')).open('w',newline='') as f:
            keys=['case_id','metric_id','is_blank','value',*manifest['expected_native']]
            w=csv.DictWriter(f,fieldnames=keys)
            w.writeheader()
            for case,metric in batch['keys']:
                w.writerow({'case_id':case,'metric_id':metric,'is_blank':'true','value':'',
                            **manifest['expected_native']})
    return generated,folder,actual,manifest


def test_complete_batch_roundtrip_fixture(tmp_path):
    _,folder,actual,m=fixture(tmp_path)
    assert m['case_count']==65 and len(m['batches'])==3
    assert all(r['status']=='pass' for r in verify(folder,actual,m))
    assert 'USERPRINCIPALNAME()' in (folder/'batch_0000.dax').read_text()
    assert 'NativeFactShips' in (folder/'batch_0000.dax').read_text()


@pytest.mark.parametrize('failure',['identity','fact_scope','missing','query','case'])
def test_fail_closed_batch_evidence(tmp_path,failure):
    _,folder,actual,m=fixture(tmp_path)
    path=actual/'batch_0000.csv'
    if failure=='identity':
        path.write_text(path.read_text().replace('unknown@aurelia.example','director@aurelia.example'))
    elif failure=='fact_scope':
        with path.open(newline='') as f:
            r=csv.DictReader(f)
            fields=r.fieldnames
            data=list(r)
        data[0]['native_fact_ship_keys']='denied'
        with path.open('w',newline='') as f:
            w=csv.DictWriter(f,fieldnames=fields)
            w.writeheader()
            w.writerows(data)
    elif failure=='missing':
        path.unlink()
    elif failure=='query':
        (folder/'batch_0000.dax').write_text('EVALUATE ROW("wrong", 0)')
    elif failure=='case':
        lines=path.read_text().splitlines()
        path.write_text('\n'.join(lines[:-1])+'\n')
    with pytest.raises(ValueError):
        verify(folder,actual,m)

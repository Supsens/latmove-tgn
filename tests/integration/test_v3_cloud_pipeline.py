"""End-to-end cloud acceptance checks, separate from measured experiments."""
import gzip
import json
import os
import platform
from dataclasses import asdict, replace

import numpy as np
import polars as pl
import pytest

pytestmark = pytest.mark.skipif(platform.system() != 'Linux' or os.getenv('STAR_TGN_CLOUD') != '1', reason='cloud preprocessing and training only')


def test_preprocessing_and_completed_flows(tmp_path, monkeypatch):
    from cloud.star_v3 import prepare_data as prep
    from latmove_tgn.data.protocol_v3 import ProtocolV3
    from latmove_tgn.features.completed_flows import FLOW_FEATURE_NAMES
    raw=tmp_path/'raw';raw.mkdir()
    auth=[];red=[]
    for base in (1,14*86400+1,21*86400+1):
        for i in range(24):
            t=base+i
            auth.append(f'{t},U{i}@D,U{i}@D,C1,C2,Kerberos,Network,LogOn,Success\n')
            if i<21:red.append(f'{t},U{i}@D,C1,C2\n')
    for name,rows in [('auth.txt.gz',auth),('redteam.txt.gz',red)]:
        with gzip.open(raw/name,'wt') as f:f.writelines(rows)
    prep.prepare_lanl(raw,tmp_path/'auth')
    with gzip.open(raw/'flows.txt.gz','wt') as f:
        f.write('0,1,C1,123,C2,445,6,3,100\n0,2,C1,123,C2,445,6,5,200\n')
    prep.add_flows(raw,tmp_path/'auth',tmp_path/'flow')
    frame=pl.read_parquet(tmp_path/'flow'/'train.parquet')
    assert frame['feature_flow_count_60s'][0]==0
    assert frame['feature_flow_count_60s'][1]==1
    assert frame['feature_flow_count_60s'][2]==2
    assert json.loads((tmp_path/'auth'/'audit.json').read_text())['positive_counts']==dict(train=21,validation=21,test=21)


def test_matrix_all_baselines_and_hybrid_controls(tmp_path, monkeypatch):
    from cloud.star_v3 import run_matrix as matrix
    from latmove_tgn.features.causal_features import FEATURE_NAMES
    from tests.unit.models.neural_helpers import neural_batches
    dataset=tmp_path/'dataset';dataset.mkdir()
    for split,offset in [('train',0),('validation',100),('test',200)]:
        rows=[]
        for batch in neural_batches():
            for i,event in enumerate(batch.events.events):
                event=replace(event,event_id=event.event_id+offset,timestamp=event.timestamp+offset,label=event.event_id%2)
                values=np.pad(batch.features[i],(0,len(FEATURE_NAMES)-batch.features.shape[1]))
                rows.append({**asdict(event),**{f'feature_{name}':float(value) for name,value in zip(FEATURE_NAMES,values,strict=True)}})
        pl.DataFrame(rows).write_parquet(dataset/(split+'.parquet'))
    (dataset/'manifest.json').write_text(json.dumps({'dataset_hash':'smoke-fixture-only','feature_columns':['feature_'+n for n in FEATURE_NAMES]}))
    monkeypatch.setattr(matrix,'GRID',[{'hidden_dim':8,'learning_rate':.001}])
    matrix.run_dataset(dataset,tmp_path/'runs',tmp_path/'cache',[42],2,list(matrix.NEURAL)+['rarity','isolation_forest','xgboost_supervised'])
    runs=list((tmp_path/'runs'/'runs').glob('*/complete.json'))
    assert len(runs)==len(matrix.NEURAL)+3+5
    full=pl.read_parquet(tmp_path/'runs'/'runs'/'star_tgn_hybrid-s42'/'scores.parquet')
    mean=pl.read_parquet(tmp_path/'runs'/'runs'/'tgn_gru_mean-s42'/'scores.parquet')
    np.testing.assert_array_equal(full['graph_score'],mean['graph_score'])
    np.testing.assert_array_equal(full['sequence_score'],mean['sequence_score'])
    np.testing.assert_allclose(mean['anomaly_score'],(mean['graph_score']+mean['sequence_score'])/2)
    a=json.loads((tmp_path/'runs'/'runs'/'star_tgn_hybrid-s42'/'manifest.json').read_text())
    b=json.loads((tmp_path/'runs'/'runs'/'tgn_gru_mean-s42'/'manifest.json').read_text())
    assert a['expert_identities']==b['expert_identities']

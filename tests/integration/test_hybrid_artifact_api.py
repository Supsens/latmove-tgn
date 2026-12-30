"""Hand-authored artifact checks: no fitting, data generation or training."""
import hashlib
import json

import polars as pl
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient


@pytest.fixture
def bundle(tmp_path):
    root=tmp_path/'results';run=root/'experiment'/'runs'/'star_tgn_hybrid-s42';run.mkdir(parents=True)
    threshold={'configured_alert_budget_per_million':1000,'validation_event_count':1000,
        'target_validation_alert_count':1,'achieved_validation_alert_count':1,
        'achieved_validation_alerts_per_million':1000.,'threshold':.5,'threshold_semantics':'strict'}
    rows=[{'event_id':i,'timestamp':i,'source':source,'destination':dest,'label':label,
           'anomaly_score':score,'is_alert':score>.5,'graph_score':.8,'sequence_score':.6,
           'gate':.5,'source_risk':.2,'destination_risk':.1,'risk_evidence':.4,'flow_coverage':0.,**threshold}
          for i,source,dest,label,score in [(1,'A','B',0,.2),(2,'A','B',1,.7),(3,'B','C',1,.7),(4,'C','D',0,.2)]]
    pl.DataFrame(rows).write_parquet(run/'scores.parquet')
    metrics={'average_precision':1.,'recall':1.,'f1':1.,'fp':0,'tp':2,'fn':0,'tn':2,'false_alerts_per_million':0.}
    manifest={'format':'star-v3-run','run_id':run.name,'model_name':'star_tgn_hybrid','seed':42,
        'dataset_hash':'d'*64,'dataset_name':'test-fixture','metrics':metrics,'protocol':{'scope':'hand-authored test fixture'},
        'configuration':{},'training_seconds':1.,'replay_seconds':.1,'rss_bytes':1024,
        'supervision':'self-supervised/unsupervised','expert_identities':{'graph':'g','sequence':'s'},**threshold}
    (run/'manifest.json').write_text(json.dumps(manifest))
    (run/'event_metrics.json').write_text(json.dumps(metrics));(run/'path_metrics.json').write_text(json.dumps({'available':False}))
    (run/'paths.json').write_text('[]')
    (run/'complete.json').write_text(json.dumps({'artifact_hashes':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in run.iterdir()}}))
    return root,run


def client(root):
    from latmove_tgn.api.hybrid_routes import create_hybrid_router
    app=FastAPI();app.include_router(create_hybrid_router(root));return TestClient(app)


def test_optional_components_and_causal_evidence(bundle):
    root,_=bundle;c=client(root)
    runs=c.get('/api/v3/runs').json();assert len(runs)==1
    run_id=runs[0]['run_id']
    assert runs[0]['model_name']=='star_tgn_hybrid'
    rows=c.get(f'/api/v3/runs/{run_id}/events?alerts_only=true').json()
    assert [r['event_id'] for r in rows]==['2','3']
    assert rows[0]['gate']==.5 and rows[0]['flow_coverage']==0.
    evidence=c.get(f'/api/v3/runs/{run_id}/evidence/2').json()
    assert [r['event_id'] for r in evidence]==['1','2']
    assert c.get(f'/api/v3/runs/{run_id}/events?from_seconds=3&to_seconds=2').status_code==400
    assert c.get('/api/v3/runs/unknown/events').status_code==404


def test_tampered_results_are_rejected(bundle):
    root,run=bundle;c=client(root);run_id=c.get('/api/v3/runs').json()[0]['run_id']
    (run/'event_metrics.json').write_text('{"average_precision":0.123}')
    assert c.get(f'/api/v3/runs/{run_id}/summary').status_code==409
    assert c.get('/api/v3/runs').json()==[]


def test_manifest_hashes_cannot_escape_run_directory(bundle):
    root,run=bundle
    payload=json.loads((run/'complete.json').read_text());payload['artifact_hashes']['../secret']='x'
    (run/'complete.json').write_text(json.dumps(payload))
    assert client(root).get('/api/v3/runs').json()==[]

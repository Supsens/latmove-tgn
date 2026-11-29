"""Resumable v3 comparison matrix. Selection never uses test labels or scores."""
from __future__ import annotations
import argparse
import copy
import hashlib
import json
import os
import time
from dataclasses import asdict
from pathlib import Path

import numpy as np
import polars as pl
import psutil
import torch
from sklearn.metrics import average_precision_score

from latmove_tgn.config import PathConfig
from latmove_tgn.contracts import AlertEdge,GroundTruthPath
from latmove_tgn.evaluation.evaluator import _load_batches,_threshold_rule_payload,_path_payload
from latmove_tgn.evaluation.event_metrics import compute_event_metrics
from latmove_tgn.evaluation.path_metrics import compute_path_metrics
from latmove_tgn.evaluation.thresholds import select_threshold_for_alert_budget,apply_alert_threshold
from latmove_tgn.features.scaling import feature_statistics,standardize
from latmove_tgn.models.base import replay_batches
from latmove_tgn.models.tgn import TGNScorer
from latmove_tgn.models.tgn_attn import TGAttentionScorer
from latmove_tgn.models.gru import GRULinkScorer
from latmove_tgn.models.star_tgn import STARTGNScorer
from latmove_tgn.models.star_tgn_v2 import STARTGNV2Scorer
from latmove_tgn.training.static_trainer_v3 import StaticGraphSAGEV3Scorer as GraphSAGELinkScorer
from latmove_tgn.models.feature_models import IsolationForestScorer,XGBoostScenarioScorer
from latmove_tgn.models.rarity import PairRarityScorer
from latmove_tgn.models.official_tgn import OfficialTGNScorer,REFERENCE_COMMIT
from latmove_tgn.models.star_tgn_hybrid import STARTGNHybridScorer
from latmove_tgn.training.hybrid_trainer import (
    train_temporal_expert,train_fusion_head,collect_expert_scores,clean_batches,training_signature,validation_ap,TrainingInterrupted,
)
from latmove_tgn.training.cloud_guard import require_cloud
from latmove_tgn.paths.builder import build_paths

GRID=[{'hidden_dim':h,'learning_rate':lr} for h in (32,64) for lr in (.001,.003)]
NEURAL={'tgn':TGNScorer,'tgn_attn':TGAttentionScorer,'gru':GRULinkScorer,
        'star_tgn':STARTGNScorer,'star_tgn_v2':STARTGNV2Scorer,'graphsage':GraphSAGELinkScorer,'official_tgn':OfficialTGNScorer}


def dump(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_suffix(path.suffix+'.tmp');temp.write_text(json.dumps(value,indent=2));temp.replace(path)


def load_data(path):
    manifest=json.loads((path/'manifest.json').read_text());columns=tuple(manifest['feature_columns'])
    data={p:_load_batches(path,p,columns) for p in ('train','validation','test')}
    if not manifest.get('already_scaled'):
        mean,std=feature_statistics(data['train'])
        for i,name in enumerate(columns):
            if 'available' in name or 'matched' in name:mean[i]=0;std[i]=1
        data={p:standardize(b,mean,std) for p,b in data.items()}
        manifest['feature_mean']=mean.tolist();manifest['feature_std']=std.tolist()
    manifest['flow_coverage_index']=columns.index('feature_flow_matched_1800s') if 'feature_flow_matched_1800s' in columns else None
    return data,manifest


def summarize_saved(run):
    test=pl.read_parquet(run/'scores.parquet');validation=pl.read_parquet(run/'validation_scores.parquet')
    rule=select_threshold_for_alert_budget(validation['anomaly_score'].to_numpy(),1000)
    values=asdict(compute_event_metrics(test['label'].to_numpy(),test['anomaly_score'].to_numpy(),rule,test['timestamp'].to_numpy()))
    # PR curves remain regenerable from predictions and need not fill the manifest.
    dump(run/'event_metrics.json',values)
    return {k:v for k,v in values.items() if not k.startswith('pr_')}


def static_scores(model,batches):
    if hasattr(model,'score_many'):return model.score_many(batches)
    if isinstance(model,IsolationForestScorer):
        raw=model._raw_anomaly(np.concatenate([b.features for b in batches]))
        return np.searchsorted(model.calibration,raw,side='right')/len(model.calibration)
    if isinstance(model,XGBoostScenarioScorer):
        return model.estimator.predict_proba(np.concatenate([b.features for b in batches]))[:,1]
    return None


def evaluate(model,data,manifest,run,name,seed,configuration,seconds):
    if (run/'complete.json').exists():return json.loads((run/'complete.json').read_text())
    run.mkdir(parents=True,exist_ok=True);started=time.perf_counter()
    model.reset_state()
    for b in clean_batches(data['train']):model.observe(b)
    validation=static_scores(model,data['validation'])
    if validation is None:validation=replay_batches(model,clean_batches(data['validation']))
    validation_events=[e for b in data['validation'] for e in b.events.events]
    pl.DataFrame([{'event_id':e.event_id,'timestamp':e.timestamp,'label':e.label,'anomaly_score':float(s)}
                  for e,s in zip(validation_events,validation,strict=True)]).write_parquet(run/'validation_scores.parquet')
    rule=select_threshold_for_alert_budget(validation,1000);threshold=_threshold_rule_payload(rule)
    rows=[];offset=0;precomputed=static_scores(model,data['test'])
    for batch in data['test']:
        clean=clean_batches((batch,))[0]
        components=model.component_scores(clean) if hasattr(model,'component_scores') else None
        scores=(precomputed[offset:offset+len(batch.events.events)] if precomputed is not None else
                components['anomaly_score'] if components else model.score_before_observe(clean))
        offset+=len(batch.events.events)
        alerts=apply_alert_threshold(scores,rule)
        for i,e in enumerate(batch.events.events):
            row={'event_id':e.event_id,'timestamp':e.timestamp,'source':e.source_host,'destination':e.destination_host,
                 'label':e.label,'anomaly_score':float(scores[i]),'is_alert':bool(alerts[i]),**threshold}
            if components:row.update({key:float(value[i]) for key,value in components.items()})
            rows.append(row)
        model.observe(clean)
    frame=pl.DataFrame(rows);frame.write_parquet(run/'scores.parquet');frame.filter(pl.col('is_alert')).write_parquet(run/'alerts.parquet')
    edges=tuple(AlertEdge(event_id=str(r['event_id']),timestamp=r['timestamp'],source=r['source'],destination=r['destination'],
                          score=r['anomaly_score'],threshold=rule.threshold,threshold_semantics=rule.threshold_semantics)
                for r in rows if r['is_alert'])
    paths=build_paths(edges,PathConfig());dump(run/'paths.json',[_path_payload(p) for p in paths])
    truth=tuple(GroundTruthPath(**{**p,'event_ids':tuple(p['event_ids'])}) for p in manifest.get('test_truth',[]))
    dump(run/'path_metrics.json',asdict(compute_path_metrics(tuple(paths),truth,manifest.get('held_out_technique'))))
    metrics=summarize_saved(run)
    model.save(run/'checkpoint'/'model.pt')
    payload={'format':'star-v3-run','run_id':run.name,'model_name':name,'seed':seed,'dataset_hash':manifest['dataset_hash'],
             'dataset_name':manifest.get('name',manifest.get('protocol',{}).get('name','LANL-v3')),
             'configuration':configuration,'protocol':manifest,'metrics':metrics,**threshold,
             'training_seconds':seconds,'replay_seconds':time.perf_counter()-started,
             'rss_bytes':psutil.Process().memory_info().rss,
             'supervision':'supervised' if name=='xgboost_supervised' else 'self-supervised/unsupervised',
             'expert_identities':getattr(model,'expert_identities',None)}
    if name=='official_tgn':payload['reference']={'commit':REFERENCE_COMMIT,'protocol_adapter':True,
        'allocation':'full host roster and indexed edges; zero node features; strictly-past neighbor queries; no test-label inputs',
        'architecture':'official memory GRU, one attention layer, mean simultaneous-message aggregation, no dropout'}
    if name=='official_tgn':payload['reference']['numerical_commit']='reuse projected memory for commit; preserve upstream assertion; no tolerance relaxation'
    if name in ('graphsage','rarity'):payload['feature_scope']='structural baseline; event/flow attributes not consumed'
    dump(run/'manifest.json',payload)
    hashes={p.relative_to(run).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in run.rglob('*') if p.is_file()}
    dump(run/'complete.json',{'model':name,'seed':seed,'metrics':metrics,'artifact_hashes':hashes})
    return metrics


def fitted(name,seed,hp,train,validation,cache,epochs,test=()):
    model=NEURAL[name](seed=seed,epochs=epochs,device='cpu',**hp)
    extra=training_signature(test,model) if name=='official_tgn' else ''
    key=hashlib.sha256((training_signature(train,model)+training_signature(validation,model)+extra
        +str([e.label for b in validation for e in b.events.events])).encode()).hexdigest()[:20]
    work=cache/name/key
    if name=='official_tgn':
        from latmove_tgn.training.official_trainer_v3 import train_official_reference
        model.prepare((*train,*validation,*test))
        train_official_reference(model,train,validation,work,patience=3)
    elif name=='graphsage':
        from latmove_tgn.training.static_trainer_v3 import train_static_graph
        train_static_graph(model,train,validation,work,patience=3)
    else:train_temporal_expert(model,train,validation,work,patience=3)
    return model,work


def run_dataset(path,output,cache,seeds,epochs,models):
    data,manifest=load_data(path);train=data['train'];validation=data['validation']
    output.mkdir(parents=True,exist_ok=True)
    dump(output/'protocol.json',manifest)
    chosen={};times={}
    for name in models:
        if name not in NEURAL:continue
        selection=output/f'{name}-selection.json'
        if selection.exists():chosen[name]=json.loads(selection.read_text())['chosen'];continue
        trials=[]
        for hp in GRID:
            start=time.perf_counter();model,_=fitted(name,42,hp,train,validation,cache,epochs,data['test'])
            ap=validation_ap(model,clean_batches(train),validation)
            trials.append({'configuration':hp,'validation_ap':ap,'seconds':time.perf_counter()-start})
            dump(output/f'{name}-trials.json',trials)
        best=max(trials,key=lambda t:t['validation_ap']);chosen[name]=best['configuration']
        dump(selection,{'chosen':chosen[name],'trials':trials,'selection_split':'validation'})
    head_choice=None
    head_selection=output/'hybrid-selection.json'
    if head_selection.exists():head_choice=json.loads(head_selection.read_text())['chosen']
    for seed in seeds:
        experts={}
        for name in models:
            run=output/'runs'/f'{name}-s{seed}'
            if name in NEURAL:
                start=time.perf_counter();model,_=fitted(name,seed,chosen[name],train,validation,cache,epochs,data['test'])
                duration=time.perf_counter()-start
                if name in ('tgn_attn','gru'):experts[name]=model
                evaluate(model,data,manifest,run,name,seed,chosen[name],duration)
            elif name in ('rarity','isolation_forest','xgboost_supervised'):
                start=time.perf_counter()
                model={'rarity':lambda:PairRarityScorer(),'isolation_forest':lambda:IsolationForestScorer(seed),
                       'xgboost_supervised':lambda:XGBoostScenarioScorer(seed)}[name]()
                model.fit(train if name=='xgboost_supervised' else clean_batches(train))
                if name=='isolation_forest':model.calibrate(clean_batches(train))
                evaluate(model,data,manifest,run,name,seed,{},time.perf_counter()-start)
        if 'tgn_attn' not in experts or 'gru' not in experts:continue
        graph,sequence=experts['tgn_attn'],experts['gru']
        gs,ss=collect_expert_scores(graph,sequence,train)
        def hybrid(hp,**flags):
            m=STARTGNHybridScorer(seed,epochs=epochs,flow_coverage_index=manifest['flow_coverage_index'],**hp,**flags)
            m.bind_experts(copy.deepcopy(graph),copy.deepcopy(sequence),gs,ss)
            return m
        if head_choice is None:
            trials=[]
            for hp in GRID:
                m=hybrid(hp);work=output/'training'/f'head-grid-{seed}-{hp["hidden_dim"]}-{hp["learning_rate"]}'
                train_fusion_head(m,train,validation,work,patience=3)
                trials.append({'configuration':hp,'validation_ap':validation_ap(m,clean_batches(train),validation)})
                dump(output/'hybrid-trials.json',trials)
            head_choice=max(trials,key=lambda t:t['validation_ap'])['configuration']
            dump(head_selection,{'chosen':head_choice,'trials':trials,'selection_split':'validation'})
        variants={'tgn_gru_mean':{'fusion':'average'},'star_tgn_hybrid':{},
                  'star_tgn_hybrid_no_risk':{'use_risk':False},
                  'star_tgn_hybrid_no_path':{'use_path_context':False},
                  'star_tgn_hybrid_no_sequence':{'use_sequence':False}}
        for name,flags in variants.items():
            run=output/'runs'/f'{name}-s{seed}'
            if (run/'complete.json').exists():continue
            start=time.perf_counter();m=hybrid(head_choice,**flags)
            train_fusion_head(m,train,validation,output/'training'/f'{name}-s{seed}',patience=3)
            evaluate(m,data,manifest,run,name,seed,{**head_choice,**flags},time.perf_counter()-start)
    regenerate(output)


def regenerate(output):
    rows=[]
    for file in output.glob('runs/*/complete.json'):
        manifest=json.loads((file.parent/'manifest.json').read_text());metrics=summarize_saved(file.parent)
        rows.append({'model':manifest['model_name'],'seed':manifest['seed'],**metrics})
    if rows:pl.DataFrame(rows).write_csv(output/'comparison.csv')


if __name__=='__main__':
    require_cloud();torch.set_num_threads(1)
    parser=argparse.ArgumentParser();parser.add_argument('dataset');parser.add_argument('--seeds',default='42,43,44,45,46')
    parser.add_argument('--epochs',type=int,default=20);parser.add_argument('--models',default='tgn_attn,gru,tgn,star_tgn,star_tgn_v2,graphsage,official_tgn,rarity,isolation_forest,xgboost_supervised')
    args=parser.parse_args();dataset=Path(args.dataset)
    # The worker supplies a deadline with time reserved for checkpoint upload.
    # Do not replace it with a fixed six-hour assumption on resumed workers.
    out=Path(os.environ['STAR_RESULTS']);cache=Path('/opt/star-v3/results/shared-expert-cache')
    datasets=[dataset] if (dataset/'manifest.json').exists() else sorted(p.parent for p in dataset.rglob('manifest.json'))
    try:
        for path in datasets:
            name=path.name if len(datasets)==1 else path.relative_to(dataset).as_posix().replace('/','-')
            run_dataset(path,out/name,cache,[int(x) for x in args.seeds.split(',')],min(args.epochs,20),args.models.split(','))
    except TrainingInterrupted as error:
        print(str(error),flush=True)
        raise SystemExit(75)

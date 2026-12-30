"""Cloud preprocessing for versioned LANL and AuthChain datasets."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from collections import Counter
from dataclasses import asdict, replace
from pathlib import Path

import numpy as np
import polars as pl

from latmove_tgn.data.lanl_parser import iter_auth_events,read_redteam_key_report
from latmove_tgn.data.labels import event_key
from latmove_tgn.data.protocol_v3 import ProtocolV3,PartitionSampler,audit_coverage
from latmove_tgn.data.splits import group_atomic_batches
from latmove_tgn.features.causal_features import CausalFeatureState,FeatureVocabulary,FEATURE_NAMES
from latmove_tgn.training.cloud_guard import require_cloud


def digest(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda:f.read(8*1024*1024),b''):h.update(chunk)
    return h.hexdigest()


def write_partition(events,state,path,flow=None):
    from latmove_tgn.features.completed_flows import FLOW_FEATURE_NAMES
    rows=[]
    names=list(FEATURE_NAMES)+(list(FLOW_FEATURE_NAMES) if flow else [])
    for batch in group_atomic_batches(events):
        features=state.transform(batch)
        if flow:
            features=np.column_stack((features,np.vstack([flow.features(e.source_host,e.destination_host,e.timestamp) for e in batch.events])))
        for e,values in zip(batch.events,features,strict=True):
            rows.append({**asdict(e),**{f'feature_{n}':float(v) for n,v in zip(names,values,strict=True)}})
        state.observe(batch)
    pl.DataFrame(rows).write_parquet(path)
    return ['feature_'+n for n in names]


def prepare_lanl(raw,out):
    protocol=ProtocolV3();out.mkdir(parents=True,exist_ok=True)
    report=read_redteam_key_report(raw/'redteam.txt.gz')
    eligible={k for k in report.keys if k[0]<protocol.end_time}
    matched=Counter();samplers={p:PartitionSampler(getattr(protocol,p+'_benign_cap'),protocol.sample_seed)
                               for p in ('train','validation','test')}
    previous=-1
    for event in iter_auth_events(raw/'auth.txt.gz'):
        if event.timestamp<previous:raise ValueError('authentication source is not chronological')
        previous=event.timestamp
        partition=protocol.partition(event.timestamp)
        if partition is None:break
        key=event_key(event)
        positive=key in eligible
        if positive:matched[key]+=1
        samplers[partition].add(replace(event,label=int(positive)))
        if event.event_id%5000000==0:print(f'Processed {event.event_id:,} LogOn events, time {event.timestamp}',flush=True)
    selected={p:tuple(e for e in s.selected() if not e.label or matched[event_key(e)]==1)
              for p,s in samplers.items()}
    positives={p:sum(e.label for e in rows) for p,rows in selected.items()}
    audit={'protocol':asdict(protocol),'positive_counts':positives,
           'eligible_redteam_keys':len(eligible),'raw_label_rows':report.raw_row_count,
           'duplicate_label_rows':report.duplicate_row_count,
           'matched_unique_keys':sum(n==1 for n in matched.values()),
           'ambiguous_keys':sum(n>1 for n in matched.values()),
           'unmatched_keys':len(eligible-set(matched)),
           'event_counts':{p:len(rows) for p,rows in selected.items()},
           'population_counts':{p:s.seen for p,s in samplers.items()},
           'label_policy':'exact unique eligible source-user/time/source-host/destination-host matches; ambiguous rows excluded',
           'sampling':'retain known unique positives and min-hash benign events across each complete partition',
           'training_contamination':'observed attacks retained; labels used for selection/evaluation, never training objective',
           'test_exposure':'LANL evidence previously examined; not an untouched test',
           'source_hashes':{n:digest(raw/n) for n in ('auth.txt.gz','redteam.txt.gz')}}
    (out/'audit.json').write_text(json.dumps(audit,indent=2))
    audit_coverage(positives,protocol)
    vocabulary=FeatureVocabulary.fit(selected['train']);state=CausalFeatureState(vocabulary)
    for name,events in selected.items():columns=write_partition(events,state,out/(name+'.parquet'))
    audit['feature_columns']=columns
    audit['dataset_hash']=hashlib.sha256(json.dumps(audit,sort_keys=True).encode()+b''.join(bytes.fromhex(digest(out/(p+'.parquet'))) for p in selected)).hexdigest()
    (out/'manifest.json').write_text(json.dumps(audit,indent=2))
    return out


def add_flows(raw,auth_dir,out):
    import duckdb
    from latmove_tgn.contracts import AuthEvent
    from latmove_tgn.features.completed_flows import FlowRecord,CompletedFlowContext
    out.mkdir(parents=True,exist_ok=True)
    frames={p:pl.read_parquet(auth_dir/(p+'.parquet')) for p in ('train','validation','test')}
    pairs=pl.concat([f.select('source_host','destination_host') for f in frames.values()]).unique().to_arrow()
    database=duckdb.connect(str(out/'flow-sort.duckdb'))
    database.execute("SET memory_limit='4GB'");database.execute('SET threads=4')
    database.register('pairs',pairs)
    # Native CSV parsing and external completion-time sort avoid loading the raw log.
    source=str(raw/'flows.txt.gz').replace("'","''")
    target=str(out/'completed-flows.parquet').replace("'","''")
    database.execute(f"""COPY (WITH flows AS (
        SELECT TRY_CAST(start_time AS BIGINT) AS start,TRY_CAST(duration AS BIGINT) AS duration,
        source,destination,TRY_CAST(protocol AS INTEGER) AS protocol,
        TRY_CAST(packets AS BIGINT) AS packets,TRY_CAST(bytes AS BIGINT) AS bytes
        FROM read_csv('{source}',header=false,columns={{'start_time':'VARCHAR','duration':'VARCHAR',
        'source':'VARCHAR','source_port':'VARCHAR','destination':'VARCHAR','destination_port':'VARCHAR',
        'protocol':'VARCHAR','packets':'VARCHAR','bytes':'VARCHAR'}}))
        SELECT f.* FROM flows f SEMI JOIN pairs p ON f.source=p.source_host AND f.destination=p.destination_host
        WHERE start>=0 AND duration>=0 AND packets>=0 AND bytes>=0 AND protocol IS NOT NULL
          AND start+duration < {30*86400}
        ORDER BY start+duration,source,destination,protocol,packets,bytes
        ) TO '{target}' (FORMAT PARQUET)""")
    database.close()
    import pyarrow.parquet as pq
    def flow_rows():
        for chunk in pq.ParquetFile(out/'completed-flows.parquet').iter_batches(batch_size=65536):
            for r in chunk.to_pylist():yield FlowRecord(**r)
    flow=CompletedFlowContext(flow_rows(),available=True)
    events={p:tuple(AuthEvent(**{k:r[k] for k in AuthEvent.__dataclass_fields__}) for r in f.iter_rows(named=True))
            for p,f in frames.items()}
    state=CausalFeatureState(FeatureVocabulary.fit(events['train']))
    for p,rows in events.items():columns=write_partition(rows,state,out/(p+'.parquet'),flow)
    manifest=json.loads((auth_dir/'manifest.json').read_text());manifest['feature_columns']=columns
    manifest['flow_source_sha256']=digest(raw/'flows.txt.gz')
    manifest['flow_policy']='same directed pair; completed strictly before authentication; 60/300/1800-second histories; available and matched indicators explicit'
    manifest['flow_matched_fraction']={p:{str(w):float(pl.read_parquet(out/(p+'.parquet'),columns=[f'feature_flow_matched_{w}s']).to_series().mean())
        for w in (60,300,1800)} for p in events}
    manifest['parent_auth_dataset_hash']=manifest['dataset_hash']
    manifest['dataset_hash']=hashlib.sha256(json.dumps(manifest,sort_keys=True).encode()+bytes.fromhex(digest(out/'completed-flows.parquet'))).hexdigest()
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2))


def prepare_authchain(out):
    from latmove_tgn.datasets.authchain import AuthChainSpec,generate_authchain,write_authchain
    from latmove_tgn.datasets.scenario_adapter import temporal_leave_one_technique_out
    from latmove_tgn.datasets.scenario_pipeline import prepare_scenario_data,scenario_event_ids
    for seed,fraction in [(20261106,.4),(20261107,.55)]:
        spec=AuthChainSpec(seed=seed,benign_events=6000,benign_chain_fraction=fraction)
        events=generate_authchain(spec);background=out/f'background-{seed}';background.mkdir(parents=True,exist_ok=True)
        write_authchain(events,background/'events.csv')
        for technique in spec.unseen_techniques:
            split=temporal_leave_one_technique_out(events,technique.name,train_end=spec.train_end,
                validation_end=spec.validation_end,known_techniques=tuple(x.name for x in spec.known_techniques))
            data=prepare_scenario_data(split,scenario_event_ids(events))
            dest=background/technique.name;dest.mkdir(exist_ok=True)
            # Scenario pipeline already uses training-only scaling; record that flag.
            for name in ('train','validation','test'):
                rows=[{**asdict(e),**{f'feature_{n}':float(v) for n,v in zip(FEATURE_NAMES,b.features[i],strict=True)}}
                      for b in getattr(data,name) for i,e in enumerate(b.events.events)]
                pl.DataFrame(rows).write_parquet(dest/(name+'.parquet'))
            payload={'name':'authchain-v3','generator_seed':seed,'benign_chain_fraction':fraction,
                     'held_out_technique':technique.name,'feature_columns':['feature_'+n for n in FEATURE_NAMES],
                     'already_scaled':True,'feature_mean':data.feature_mean,'feature_std':data.feature_std,
                     'test_truth':[asdict(p) for p in data.test_truth],
                     'test_events':[asdict(e) for e in data.test_events],
                     'scope':'synthetic held-out-technique and path experiment; not a LANL or real zero-day claim'}
            payload['dataset_hash']=hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()
            (dest/'manifest.json').write_text(json.dumps(payload,indent=2))


if __name__=='__main__':
    require_cloud()
    parser=argparse.ArgumentParser();parser.add_argument('mode',choices=['auth','flow','synthetic']);args=parser.parse_args()
    data=Path(os.environ['STAR_DATA']);out=Path(os.environ['STAR_RESULTS'])
    if args.mode=='auth':prepare_lanl(data/'raw',out/'lanl-auth')
    elif args.mode=='flow':add_flows(data/'raw',Path(os.environ.get('STAR_AUTH_DATA','/opt/star-v3/results/003-prepare-auth/lanl-auth')),out/'lanl-flow')
    else:prepare_authchain(out/'authchain')

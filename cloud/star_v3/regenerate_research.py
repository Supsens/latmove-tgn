"""Cloud-only regeneration of descriptive and paired tables from predictions."""
import argparse
import hashlib
import json
import os
import time
from dataclasses import asdict
from pathlib import Path

import numpy as np
import polars as pl

from latmove_tgn.contracts import AlertEdge,GroundTruthPath,SuspiciousPath
from latmove_tgn.evaluation.event_metrics import compute_event_metrics
from latmove_tgn.evaluation.thresholds import select_threshold_for_alert_budget
from latmove_tgn.evaluation.paired_v3 import paired_ap_difference,paired_scenario_path_difference
from latmove_tgn.training.cloud_guard import require_cloud


def read_paths(path):
    return tuple(SuspiciousPath(row['path_id'],tuple(AlertEdge(**e) for e in row['edges']),row['score'],row['aggregation'])
                 for row in json.loads((path/'paths.json').read_text()))


def write_json(path,value):
    temp=path.with_suffix(path.suffix+'.tmp')
    temp.write_text(json.dumps(value,indent=2));temp.replace(path)


def write_csv(frame,path):
    temp=path.with_suffix(path.suffix+'.tmp')
    frame.write_csv(temp);temp.replace(path)


def regenerate(roots,output,repetitions=2000):
    require_cloud();output.mkdir(parents=True,exist_ok=True);runs={};rows=[]
    for root in roots:
        for marker in sorted(root.rglob('complete.json')):
            run=marker.parent
            if run.parent.name!='runs':continue
            completion=json.loads(marker.read_text());manifest=json.loads((run/'manifest.json').read_text())
            if manifest.get('format')!='star-v3-run':continue
            for name in ('manifest.json','scores.parquet','validation_scores.parquet','paths.json'):
                if hashlib.sha256((run/name).read_bytes()).hexdigest()!=completion['artifact_hashes'][name]:
                    raise ValueError(f'Artifact hash mismatch: {run/name}')
            data=pl.read_parquet(run/'scores.parquet',columns=['event_id','timestamp','label','anomaly_score']).sort('event_id')
            validation=pl.read_parquet(run/'validation_scores.parquet',columns=['anomaly_score'])
            rule=select_threshold_for_alert_budget(validation['anomaly_score'].to_numpy(),1000)
            metrics=asdict(compute_event_metrics(data['label'].to_numpy(),data['anomaly_score'].to_numpy(),rule,data['timestamp'].to_numpy()))
            metrics={k:v for k,v in metrics.items() if not k.startswith('pr_')}
            for name,value in metrics.items():
                prior=manifest['metrics'].get(name)
                if value is not None and (prior is None or not np.isclose(value,prior,rtol=1e-10,atol=1e-12)):
                    raise ValueError(f'Metric regeneration mismatch: {run} {name}')
            key=(manifest['dataset_hash'],manifest['model_name'],manifest['seed'])
            runs[key]=(run,manifest,data)
    for (dataset,model,seed),(run,manifest,data) in runs.items():
        rows.append({'dataset_hash':dataset,'dataset':run.parent.parent.name,'model':model,'seed':seed,
            'supervision':manifest['supervision'],**manifest['metrics'],
            'replay_and_export_seconds':manifest['replay_seconds'],'process_rss_bytes':manifest['rss_bytes']})
    if not rows:raise ValueError('No completed run artifacts found')
    write_csv(pl.DataFrame(rows),output/'regenerated_per_seed.csv')
    grouped=pl.DataFrame(rows).group_by('dataset_hash','dataset','model','supervision').agg(
        pl.len().alias('seed_count'),pl.col('average_precision').mean().alias('ap_mean'),pl.col('average_precision').std().fill_null(0).alias('ap_std'),
        pl.col('recall').mean().alias('recall_mean'),pl.col('f1').mean().alias('f1_mean'),
        pl.col('false_alerts_per_million').mean().alias('false_alerts_per_million_mean'))
    write_csv(grouped.sort('dataset','ap_mean',descending=[False,True]),output/'comparison.csv')
    paired=[];path_results=[];pending=[]
    for dataset in sorted({key[0] for key in runs}):
        methods=sorted({key[1] for key in runs if key[0]==dataset})
        for comparator in methods:
            if comparator=='star_tgn_hybrid':continue
            if time.time()>float(os.environ.get('STAR_TGN_DEADLINE','inf')):
                raise SystemExit(75)
            seeds=[s for s in (42,43,44,45,46) if (dataset,'star_tgn_hybrid',s) in runs and (dataset,comparator,s) in runs]
            if len(seeds)<5:
                pending.append({'dataset_hash':dataset,'comparator':comparator,'matched_seeds':seeds,'reason':'all five final seeds required for paired inference'});continue
            a=[runs[(dataset,'star_tgn_hybrid',s)] for s in seeds];b=[runs[(dataset,comparator,s)] for s in seeds]
            identity=a[0][2].select('event_id','timestamp','label')
            if any(not row[2].select('event_id','timestamp','label').equals(identity) for row in [*a,*b]):
                raise ValueError('Paired predictions do not contain the identical evaluation stream')
            protocol=a[0][1]['protocol'];synthetic='test_truth' in protocol
            output_file=output/f'paired-{dataset[:12]}-{comparator}.json'
            input_hash=hashlib.sha256(b''.join((row[0]/'complete.json').read_bytes() for row in [*a,*b])+str(repetitions).encode()).hexdigest()
            result=json.loads(output_file.read_text()) if output_file.exists() else {}
            if result.get('input_hash')!=input_hash:
                result=paired_ap_difference(identity['label'].to_numpy(),np.vstack([r[2]['anomaly_score'].to_numpy() for r in a]),
                    np.vstack([r[2]['anomaly_score'].to_numpy() for r in b]),identity['timestamp'].to_numpy(),
                    block_seconds=3600 if synthetic else 86400,repetitions=repetitions)
                result.update(dataset_hash=dataset,dataset=a[0][0].parent.parent.name,comparator=comparator,seeds=seeds,input_hash=input_hash)
                write_json(output_file,result)
            paired.append({k:v for k,v in result.items() if k not in ('ci95','seeds') }|{'ci95_low':result['ci95'][0],'ci95_high':result['ci95'][1]})
            if synthetic:
                truth=tuple(GroundTruthPath(**{**p,'event_ids':tuple(p['event_ids'])}) for p in protocol['test_truth'])
                path_result=paired_scenario_path_difference([read_paths(r[0]) for r in a],[read_paths(r[0]) for r in b],truth,repetitions=repetitions)
                path_result.update(dataset_hash=dataset,comparator=comparator)
                path_results.append(path_result)
    # Flow removal changes the feature/dataset hash, not the selected events.
    # Pair these views only after verifying their complete event identities.
    hybrid_datasets={key[0]:row for key,row in runs.items() if key[1]=='star_tgn_hybrid' and 'test_truth' not in row[1]['protocol']}
    flow_sets=[d for d,r in hybrid_datasets.items() if r[1]['protocol'].get('flow_coverage_index') is not None]
    auth_sets=[d for d,r in hybrid_datasets.items() if r[1]['protocol'].get('flow_coverage_index') is None]
    for flow_dataset in flow_sets:
        for auth_dataset in auth_sets:
            seeds=[s for s in (42,43,44,45,46) if (flow_dataset,'star_tgn_hybrid',s) in runs and (auth_dataset,'star_tgn_hybrid',s) in runs]
            if len(seeds)<5:
                pending.append({'dataset_hash':flow_dataset,'comparator':'hybrid_authentication_only','matched_seeds':seeds,'reason':'all five matched feature-view seeds required'});continue
            if time.time()>float(os.environ.get('STAR_TGN_DEADLINE','inf')):raise SystemExit(75)
            a=[runs[(flow_dataset,'star_tgn_hybrid',s)] for s in seeds]
            b=[runs[(auth_dataset,'star_tgn_hybrid',s)] for s in seeds]
            identity=a[0][2].select('event_id','timestamp','label')
            if any(not row[2].select('event_id','timestamp','label').equals(identity) for row in [*a,*b]):
                raise ValueError('Flow ablation views do not share the same evaluation events')
            output_file=output/f'paired-flow-{flow_dataset[:12]}-{auth_dataset[:12]}.json'
            input_hash=hashlib.sha256(b''.join((row[0]/'complete.json').read_bytes() for row in [*a,*b])+str(repetitions).encode()).hexdigest()
            result=json.loads(output_file.read_text()) if output_file.exists() else {}
            if result.get('input_hash')!=input_hash:
                result=paired_ap_difference(identity['label'].to_numpy(),np.vstack([r[2]['anomaly_score'].to_numpy() for r in a]),np.vstack([r[2]['anomaly_score'].to_numpy() for r in b]),identity['timestamp'].to_numpy(),repetitions=repetitions)
                result.update(dataset_hash=flow_dataset,auth_dataset_hash=auth_dataset,dataset=a[0][0].parent.parent.name,comparator='hybrid_authentication_only',seeds=seeds,input_hash=input_hash)
                write_json(output_file,result)
            paired.append({k:v for k,v in result.items() if k not in ('ci95','seeds')}|{'ci95_low':result['ci95'][0],'ci95_high':result['ci95'][1]})
    if paired:write_csv(pl.DataFrame(paired),output/'paired_ap.csv')
    write_json(output/'paired_paths.json',path_results)
    write_json(output/'pending_pairs.json',pending)
    write_json(output/'analysis_manifest.json',{'run_count':len(runs),'paired_comparisons':len(paired),
        'bootstrap_repetitions':repetitions,'lanl_block_seconds':86400,'synthetic_block_seconds':3600,
        'prediction_hashes_checked':True,'metrics_regenerated':True,'incomplete_pairs':len(pending),
        'limitations':['Training duration from resumed/cache-loaded invocations is not total training time.',
          'Reported runtime includes replay and artifact export; RSS is process memory at completion, not peak memory.',
          'Path uncertainty is scenario-resampled for detection, true-edge coverage and exact recovery; no LANL path truth is invented.',
          'Multiple comparisons are exploratory; percentile intervals are not multiplicity-adjusted.']})


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('roots',nargs='+');parser.add_argument('--output');parser.add_argument('--repetitions',type=int,default=2000)
    args=parser.parse_args();regenerate([Path(x) for x in args.roots],Path(args.output or os.environ['STAR_RESULTS']),args.repetitions)

"""Read-only, integrity-checked API for versioned STAR v3 prediction artifacts."""
from __future__ import annotations
import hashlib
import json
from pathlib import Path, PurePosixPath

import polars as pl
from fastapi import APIRouter, HTTPException, Query

from latmove_tgn.api.schemas import EventRecord, PathRecord

PUBLIC_FILES=('manifest.json','scores.parquet','event_metrics.json','path_metrics.json','paths.json')
COMPONENTS=('graph_score','sequence_score','gate','source_risk','destination_risk','risk_evidence','flow_coverage')


def digest(path):
    result=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):result.update(chunk)
    return result.hexdigest()


class HybridArtifactRepository:
    def __init__(self,root):
        self.root=Path(root).resolve();self.validated={}

    def index(self):
        return {hashlib.sha256(p.parent.relative_to(self.root).as_posix().encode()).hexdigest()[:20]:p.parent
                for p in self.root.rglob('complete.json') if p.parent.parent.name=='runs'} if self.root.exists() else {}

    def checked(self,path):
        path=path.resolve()
        if not path.is_relative_to(self.root):raise ValueError('run outside configured directory')
        complete=json.loads((path/'complete.json').read_text())
        hashes=complete['artifact_hashes']
        for name in hashes:
            parts=PurePosixPath(name)
            if parts.is_absolute() or '..' in parts.parts or '\\' in name or ':' in name:
                raise ValueError('unsafe artifact path')
        stamp=tuple(((path/n).stat().st_mtime_ns,(path/n).stat().st_size) for n in ('complete.json',*PUBLIC_FILES))
        if self.validated.get(path)!=stamp:
            for name in PUBLIC_FILES:
                candidate=(path/name).resolve()
                if not candidate.is_relative_to(path) or hashes.get(name)!=digest(candidate):
                    raise ValueError('prediction/metadata integrity check failed')
            manifest=json.loads((path/'manifest.json').read_text())
            if manifest.get('format')!='star-v3-run':raise ValueError('unsupported artifact format')
            self.validated[path]=stamp
        return json.loads((path/'manifest.json').read_text())

    def resolve(self,run_id):
        path=self.index().get(run_id)
        if path is None:raise HTTPException(404,'run not found')
        try:return path,self.checked(path)
        except (ValueError,OSError,KeyError,TypeError) as error:
            raise HTTPException(409,'Saved predictions or metadata failed integrity validation') from error

    def summary(self,run_id,path,manifest):
        protocol=manifest.get('protocol',{})
        return {'run_id':run_id,'model_name':manifest['model_name'],'seed':manifest['seed'],
            'dataset_name':manifest['dataset_name'],'dataset_hash':manifest['dataset_hash'],
            'dataset_label':path.parent.parent.name,'metrics':manifest['metrics'],
            'supervision':manifest['supervision'],'configuration':manifest['configuration'],
            'training_seconds':manifest['training_seconds'],'replay_seconds':manifest['replay_seconds'],
            'rss_bytes':manifest['rss_bytes'],'expert_identities':manifest.get('expert_identities'),
            'threshold':manifest['threshold'],'threshold_semantics':manifest['threshold_semantics'],
            'configured_alert_budget_per_million':manifest['configured_alert_budget_per_million'],
            'achieved_validation_alerts_per_million':manifest['achieved_validation_alerts_per_million'],
            'flow_features':bool(protocol.get('flow_policy')),'reference':manifest.get('reference'),
            'path_metrics':json.loads((path/'path_metrics.json').read_text()),
            'protocol':{k:protocol[k] for k in ('name','scope','sampling','test_exposure','training_contamination',
                'flow_policy','flow_matched_fraction','positive_counts','held_out_technique','generator_seed') if k in protocol},
            'integrity':'prediction and metadata hashes verified'}

    def runs(self):
        rows=[]
        for run_id,path in self.index().items():
            try:rows.append(self.summary(run_id,path,self.checked(path)))
            except (ValueError,OSError,KeyError,TypeError):continue
        return sorted(rows,key=lambda r:(r['dataset_label'],r['model_name'],r['seed']))

    def events(self,path,from_seconds=None,to_seconds=None,alerts_only=False,limit=2000,host=None):
        frame=pl.scan_parquet(path/'scores.parquet')
        if from_seconds is not None:frame=frame.filter(pl.col('timestamp')>=from_seconds)
        if to_seconds is not None:frame=frame.filter(pl.col('timestamp')<to_seconds)
        if alerts_only:frame=frame.filter(pl.col('is_alert'))
        if host:frame=frame.filter((pl.col('source')==host)|(pl.col('destination')==host))
        return self.records(frame.sort('timestamp','event_id').head(limit).collect())

    @staticmethod
    def records(frame):
        rows=frame.iter_rows(named=True)
        result=[]
        for row in rows:
            payload={k:row[k] for k in EventRecord.model_fields if k in row}
            payload.update(event_id=str(row['event_id']),timestamp_seconds=int(row['timestamp']))
            record=EventRecord(**payload)
            expected=record.anomaly_score>=record.threshold if record.threshold_semantics=='inclusive' else record.anomaly_score>record.threshold
            if record.is_alert!=expected:raise HTTPException(409,'saved alert flag disagrees with threshold')
            result.append(record)
        return result


def create_hybrid_router(root):
    repository=HybridArtifactRepository(root);router=APIRouter(prefix='/api/v3')

    @router.get('/runs')
    def list_runs():return repository.runs()

    @router.get('/runs/{run_id}/summary')
    def summary(run_id:str):
        path,manifest=repository.resolve(run_id);return repository.summary(run_id,path,manifest)

    @router.get('/runs/{run_id}/events',response_model=list[EventRecord],response_model_exclude_none=True)
    def events(run_id:str,from_seconds:int|None=Query(None,ge=0),to_seconds:int|None=Query(None,ge=0),
               alerts_only:bool=False,limit:int=Query(2000,ge=1,le=5000),host:str|None=None):
        if from_seconds is not None and to_seconds is not None and from_seconds>=to_seconds:
            raise HTTPException(400,'from_seconds must be before to_seconds')
        path,_=repository.resolve(run_id)
        return repository.events(path,from_seconds,to_seconds,alerts_only,limit,host)

    @router.get('/runs/{run_id}/evidence/{event_id}',response_model=list[EventRecord],response_model_exclude_none=True)
    def evidence(run_id:str,event_id:int,lookback:int=Query(1800,ge=1,le=86400),limit:int=Query(200,ge=1,le=1000)):
        path,_=repository.resolve(run_id);frame=pl.scan_parquet(path/'scores.parquet')
        found=frame.filter(pl.col('event_id')==event_id).collect()
        if len(found)!=1:raise HTTPException(404,'event not found')
        target=found.row(0,named=True);timestamp=target['timestamp'];hosts=[target['source'],target['destination']]
        # Related past events are context, not a claim that they caused the alert.
        candidates=frame.filter((pl.col('timestamp')>=max(0,timestamp-lookback))&(pl.col('timestamp')<timestamp)
            &(pl.col('source').is_in(hosts)|pl.col('destination').is_in(hosts))).sort('timestamp','event_id').tail(limit-1).collect()
        return repository.records(pl.concat([candidates,found]).sort('timestamp','event_id'))

    @router.get('/runs/{run_id}/paths',response_model=list[PathRecord])
    def paths(run_id:str):
        path,_=repository.resolve(run_id);records=[]
        for row in json.loads((path/'paths.json').read_text()):
            edges=[{**{k:e[k] for k in ('event_id','source','destination','threshold','threshold_semantics')},
                    'timestamp_seconds':e['timestamp'],'anomaly_score':e['score']} for e in row['edges']]
            records.append(PathRecord(**{**row,'edges':edges}))
        return records

    return router

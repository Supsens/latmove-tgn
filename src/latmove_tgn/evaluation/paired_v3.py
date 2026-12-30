"""Regenerate metrics and paired uncertainty from saved predictions."""
import numpy as np
from sklearn.metrics import average_precision_score


def paired_ap_difference(labels,score_a,score_b,timestamps,block_seconds=86400,
                         repetitions=2000,seed=20261106):
    """Resample common temporal blocks and seeds together, preserving pairing.

    Scores have shape (training_seed,event); the labels/times are shared. Positive
    values favor A. Replicates with no positives are explicitly counted, not zeros.
    """
    labels=np.asarray(labels);a=np.atleast_2d(score_a);b=np.atleast_2d(score_b)
    timestamps=np.asarray(timestamps)
    if a.shape!=b.shape or a.shape[1]!=len(labels) or timestamps.shape!=labels.shape:
        raise ValueError('paired scores require matching seeds and events')
    if not np.isfinite(a).all() or not np.isfinite(b).all():raise ValueError('non-finite scores')
    blocks=timestamps//block_seconds;unique=np.unique(blocks)
    if len(unique)<2:raise ValueError('at least two temporal blocks required')
    block_ids=np.searchsorted(unique,blocks)
    def prepared(values):
        order=np.argsort(-values,kind='stable')
        ends=np.r_[np.flatnonzero(values[order][1:]!=values[order][:-1]),len(values)-1]
        return order,ends
    rankings=[(prepared(x),prepared(y)) for x,y in zip(a,b,strict=True)]
    def weighted_ap(ranking,weights):
        order,ends=ranking;w=weights[order]
        positive=np.cumsum(w*labels[order])[ends];total=np.cumsum(w)[ends]
        precision=np.divide(positive,total,out=np.zeros_like(positive,dtype=float),where=total>0)
        return float(np.sum(precision*np.diff(np.r_[0,positive]))/positive[-1])
    rng=np.random.default_rng(seed);samples=[];dropped=0
    observed=np.mean([average_precision_score(labels,x)-average_precision_score(labels,y) for x,y in zip(a,b,strict=True)])
    for _ in range(repetitions):
        counts=np.bincount(rng.integers(0,len(unique),len(unique)),minlength=len(unique))
        weights=counts[block_ids]
        if np.dot(weights,labels)==0:dropped+=1;continue
        seeds=np.bincount(rng.integers(0,len(a),len(a)),minlength=len(a))
        samples.append(sum(seeds[s]*(weighted_ap(rankings[s][0],weights)-weighted_ap(rankings[s][1],weights))
            for s in np.flatnonzero(seeds))/len(a))
    if not samples:raise ValueError('no bootstrap replicate contained positives')
    return {'mean_ap_difference':float(observed),'ci95':np.quantile(samples,[.025,.975]).tolist(),
            'replicates':len(samples),'no_positive_replicates':dropped,'block_seconds':block_seconds,
            'seed_count':len(a),'method':'paired temporal-block and training-seed percentile bootstrap'}


def paired_scenario_path_difference(predicted_a,predicted_b,truth,repetitions=2000,seed=20261106):
    """Paired scenario and seed resampling; no invented LANL path truth.

    Coverage is weighted by the number of true edges and exact recovery by
    number of true paths. False paths outside labelled scenarios remain in the
    aggregate precision metric rather than receiving an arbitrary scenario.
    """
    if len(predicted_a)!=len(predicted_b) or not predicted_a or not truth:
        raise ValueError('paired predictions and scenario truth are required')
    scenarios=sorted({p.scenario_id for p in truth})
    if len(scenarios)<2:raise ValueError('at least two scenarios required')
    grouped=[[p for p in truth if p.scenario_id==scenario] for scenario in scenarios]
    den=np.array([[1,len({e for p in rows for e in p.event_ids}),len(rows)] for rows in grouped],dtype=float)
    def numerators(seed_paths):
        values=[]
        for paths in seed_paths:
            ids={e for p in paths for e in p.event_ids};sequences={p.event_ids for p in paths}
            values.append([[int(bool(ids & {e for p in rows for e in p.event_ids})),
                len(ids & {e for p in rows for e in p.event_ids}),sum(p.event_ids in sequences for p in rows)] for rows in grouped])
        return np.asarray(values,dtype=float)
    a=numerators(predicted_a);b=numerators(predicted_b)
    observed=np.mean((a.sum(axis=1)-b.sum(axis=1))/den.sum(axis=0),axis=0)
    rng=np.random.default_rng(seed);samples=[]
    for _ in range(repetitions):
        scenario_ids=rng.integers(0,len(scenarios),len(scenarios));seed_ids=rng.integers(0,len(a),len(a))
        delta=(a[seed_ids][:,scenario_ids].sum(axis=1)-b[seed_ids][:,scenario_ids].sum(axis=1))/den[scenario_ids].sum(axis=0)
        samples.append(delta.mean(axis=0))
    bounds=np.quantile(samples,[.025,.975],axis=0)
    return {'method':'paired scenario and training-seed percentile bootstrap','scenario_count':len(scenarios),
        'seed_count':len(a),'replicates':repetitions,'differences':{name:{'mean':float(observed[i]),'ci95':bounds[:,i].tolist()}
        for i,name in enumerate(('scenario_detection_rate','true_edge_coverage','exact_path_recovery'))}}

"""One external replay per fitted regime. No model fitting or target-dependent cutoff."""
import argparse
import csv
import json
from pathlib import Path

import numpy as np
import polars as pl
import torch
from scipy.special import expit
from threadpoolctl import threadpool_limits

from scripts import multisite_training as fit
from scripts.shadow_publication import measures
from results_final_delivery.supervised_temporal_shadow import network as n, study

ROOT=fit.ROOT
ARCH=ROOT/"results_final_delivery"
OUT=ARCH/"multisite_eval_v1"
REGIMES=("multi_source","lanl_only")


def checked_join(events,refs):
    if (not events["event_id"].equals(refs["event_id"]) or events["event_id"].n_unique()!=len(events)
            or events["event_id"].null_count() or "label" in events):
        raise ValueError("Misaligned event/label identity")
    return events.hstack(refs.drop("event_id"))


def integer_clock(f):
    t=f.schema["timestamp"]
    if t.is_integer():
        return f
    if isinstance(t,pl.Datetime):
        return f.with_columns(pl.col("timestamp").dt.epoch("s"))
    raise ValueError("Expected explicit timestamp coordinate")


def summarize(y,s,threshold,how):
    r=measures(y,s,threshold,how)
    if r["positives"] in (0,r["events"]):
        r["average_precision"]=None
    r["distinct_scores"]=len(np.unique(s))
    return r


def csvout(path,rows):
    with path.open("w",encoding="utf-8",newline="") as stream:
        w=csv.DictWriter(stream,fieldnames=list(rows[0]),lineterminator="\n")
        w.writeheader();w.writerows(rows)


def predict(models,voc,frame,offset=0):
    e=n.encode(frame.select(n.FIELDS),voc); ids=np.arange(offset,len(frame))
    seeds={f"{a}_s{seed}":n.predict(net,e,ids) for a in fit.BASE[:2] for seed,net in zip(fit.SEEDS,models[a])}
    scores={a:np.mean([seeds[f"{a}_s{s}"] for s in fit.SEEDS],axis=0) for a in fit.BASE[:2]}
    coef,bias=models["logistic"]
    scores["logistic"]=expit(e.current[ids]@coef+bias)
    scores["history_xgb"]=models["history_xgb"].predict_proba(study.tree_inputs(e,ids,True))[:,1]
    for a in fit.ARMS[4:]:
        scores[a]=models[a].predict_proba(fit.meta_x(scores,a))[:,1]
    return {**scores,**seeds}


def external(guzu,rba,unraveled):
    g=integer_clock(pl.read_parquet(guzu))
    if set(g["label"].unique())!={0,1} or not g["timestamp"].is_sorted():
        raise ValueError("Unrecognized controlled fixture")
    g=g.select(*n.FIELDS,"label").with_row_index("event_id")
    r=checked_join(pl.read_parquet(rba/"events.parquet"),pl.read_parquet(rba/"labels.parquet"))
    u=pl.read_parquet(unraveled).with_row_index("event_id")
    pools=[("guzu","project_new_synthetic_campaign",[g],["label"]),
           ("rba","project_new_synthesized_single_service",[r],["label","attack_ip_proxy"]),
           ("unraveled_partial","retrospective_site_stage",u.partition_by("cohort",maintain_order=True),["label"])]
    return pools


def scorecard(out,store,models_meta):
    rows=[];seeds=[]
    for p,regime,cohort,kind,endpoint in store:
        f=pl.read_parquet(out/p); y=f[endpoint].to_numpy()
        rr=[]
        for a in fit.ARMS:
            rule=models_meta[regime]["rules"][a]
            m=summarize(y,f[a].to_numpy(),rule["threshold"],rule["threshold_semantics"])
            rr.append(dict(cohort=cohort,grade=kind,endpoint=endpoint,regime=regime,arm=a,
                 rank=None,**m))
        for row in rr:
            ap=row["average_precision"]
            row["rank"]=None if ap is None else 1+sum(q["average_precision"]>ap+1e-12 for q in rr)
        rows.extend(rr)
        for a in fit.BASE[:2]:
            for seed in fit.SEEDS:
                ss=f[f"{a}_s{seed}"].to_numpy()
                m=summarize(y,ss,1.,"strict")
                seeds.append(dict(cohort=cohort,grade=kind,endpoint=endpoint,regime=regime,arm=a,seed=seed,
                    events=len(y),positives=int(y.sum()),average_precision=m["average_precision"]))
    return rows,seeds


def run(out,guzu,rba):
    if out.exists(): raise FileExistsError(out)
    frozen=json.loads((fit.OUT/"freeze.json").read_bytes())
    if frozen["plan_sha256"]!=fit.PLAN_HASH or any(n.sha(fit.OUT/r/"receipt.json")!=frozen["receipts"][r] for r in REGIMES):
        raise ValueError("Unverified frozen fit")
    unr=ROOT/".build/unraveled-shadow-data/partial-standard-v1/events.parquet"
    if n.sha(unr)!="5bec762f94655882d71b2da0d901f9a0ea67307c7236f80133d8787ca47f6c43":
        raise ValueError("Unraveled input differs")
    if n.sha(guzu)!="68f3ff5fb31d558b2929a3c996b84bd6d33346b5baacef33da404d6a8ebc3759":
        raise ValueError("Unrecognized controlled-login release")
    intake=json.loads((rba/"receipt.json").read_bytes())
    if n.sha(rba/"receipt.json")!="cfaafa92e87ab4ce7e8fa86420b722e9962fb9c521f8fed5aa98aecd85873820" or intake["release"]!="das-group/rba-dataset v1.0.0" or intake["min_requested_rows"]!=200000 or any(
            n.sha(rba/k)!=v for k,v in intake["files_sha256"].items()):
        raise ValueError("Unrecognized RBA input or provenance")
    inputs={"guzu":n.sha(guzu),"rba_events":n.sha(rba/"events.parquet"),"rba_labels":n.sha(rba/"labels.parquet"),
             "rba_intake":n.sha(rba/"receipt.json"),"unraveled":n.sha(unr),"synthetic_partitions":study.SYN_SHA}
    target=external(guzu,rba,unr)
    # Fixed, separately identified in-domain test; include train + validation as *unlabeled* warmup.
    syn=[study.checked_partition(study.SYNTH/(p+".parquet"),study.SYN_SHA[p],labeled=p=="test") for p in ("train","validation","test")]
    out.mkdir();torch.set_num_threads(2);store=[];metas={}
    with threadpool_limits(2):
        for regime in REGIMES:
            models,voc,metas[regime]=fit.restore(fit.OUT/regime)
            for name,kind,parts,endpoints in target:
                accum=[]
                for part in parts:
                    scores=predict(models,voc,part)
                    accum.append(part.select("event_id",*endpoints).with_columns([pl.Series(a,v) for a,v in scores.items()]))
                fn=regime+"-"+name+".parquet"
                pl.concat(accum).write_parquet(out/fn)
                for e in endpoints: store.append((fn,regime,name,kind,e))
                print(regime,name,len(pl.concat(accum)),flush=True)
            scores=predict(models,voc,study.stack_frames(*syn),len(syn[0])+len(syn[1]))
            fn=regime+"-synthetic_time.parquet"
            decisions={}
            for a in fit.ARMS:
                rule=metas[regime]["rules"][a]
                decisions["flag_"+a]=(np.greater_equal if rule["threshold_semantics"]=="inclusive" else np.greater)(
                    scores[a],rule["threshold"])
            syn[2].select("event_id","timestamp","label").with_columns([pl.Series(a,v) for a,v in {**scores,**decisions}.items()]).write_parquet(out/fn)
            store.append((fn,regime,"synthetic_time","known_publisher_temporal_test","label"))
    rows,seeds=scorecard(out,store,metas)
    csvout(out/"ranking.csv",rows);csvout(out/"neural_seeds.csv",seeds)
    fit.dump(out/"receipt.json",{"freeze_sha256":n.sha(fit.OUT/"freeze.json"),"policy_sha256":fit.PLAN_HASH,
             "scoring_code_sha256":n.sha(Path(__file__)),"inputs":inputs,"ledgers":store,
             "files":{p.name:n.sha(p) for p in sorted(out.iterdir())}})


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,default=OUT);p.add_argument("--guzu",type=Path,required=True)
    p.add_argument("--rba",type=Path,default=ROOT/".build/multisite-rba-v1")
    args=p.parse_args();run(args.out,args.guzu,args.rba)

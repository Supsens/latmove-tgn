"""Fit multi-publisher temporal detectors without loading any external assessment data."""
import argparse
from dataclasses import asdict
import json
import os
import platform
from pathlib import Path
from zipfile import ZipFile

os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG",":4096:8")
import numpy as np
import polars as pl
from scipy.special import expit
from sklearn.linear_model import LogisticRegression
from threadpoolctl import threadpool_limits
import torch
from xgboost import XGBClassifier

from results_final_delivery.supervised_temporal_shadow import network as n, study

ROOT=Path(__file__).resolve().parents[1]
PLAN=ROOT/"docs/superpowers/plans/2026-11-25-multisite-fit.md"
PLAN_HASH="35563478df4f7dc296c98d5b7da8b909c114a1e961ead6508bc2d6ffb71d65d4"
OUT=ROOT/"results_final_delivery/multisite_fit_v1"
SEEDS=(42,43,44)
BASE=("tgnn","no_neighbors","logistic","history_xgb")
ARMS=(*BASE,"tgnn_xgb_stack","tree_only_stack")


def dump(p,x):
    p.write_text(json.dumps(x,indent=2,sort_keys=True,allow_nan=False)+"\n",encoding="utf-8")


def shared_vocab(frames):
    voc=[n.Vocabulary.fit(f) for f in frames]
    return n.Vocabulary(*(tuple(sorted({x for v in voc for x in getattr(v,field)})) for field in ("auth","logon")))


def block_encode(frames,vocab):
    # Each frame starts with an empty state. Shift *indices*, never timestamps.
    encs=[n.encode(f,vocab) for f in frames]
    shifted=[]; offset=0
    for e in encs:
        shifted.append(np.where(e.index<0,-1,e.index+offset))
        offset+=len(e.time)
    return n.Encoded(np.concatenate([e.current for e in encs]),np.concatenate([e.time for e in encs]),
                     np.concatenate(shifted),np.concatenate([e.role for e in encs]))


def equal_mass(labels,balance_class):
    count=sum(len(v) for v in labels)
    parts=[]
    for y in labels:
        y=np.asarray(y)
        if not len(y) or not np.isin(y,[0,1]).all():
            raise ValueError("Invalid development labels")
        if balance_class and (not y.any() or y.all()):
            raise ValueError("Base development source needs both classes")
        w=np.where(y==1,np.sqrt((len(y)-y.sum())/max(1,y.sum())) if balance_class else 1.,1.)
        parts.append(w*(count/(len(labels)*w.sum())))
    return np.concatenate(parts)


def halfway(time):
    t=np.asarray(time)
    if len(t)<2 or np.any(np.diff(t)<0):
        raise ValueError("Validation clock must be sorted and splittable")
    k=int(np.searchsorted(t,t[len(t)//2-1],side="right"))
    if k>=len(t):
        raise ValueError("Validation midpoint has no whole-second suffix")
    return k


def split_stack(arrays,cuts):
    if len(arrays)!=len(cuts) or any(not 0<c<len(a) for a,c in zip(arrays,cuts)):
        raise ValueError("Each development source needs two disjoint folds")
    return np.concatenate([a[:c] for a,c in zip(arrays,cuts)]),np.concatenate([a[c:] for a,c in zip(arrays,cuts)])


def partitions():
    if n.sha(study.PACKAGE)!=study.PACKAGE_SHA:
        raise ValueError("Unrecognized LANL corpus")
    with ZipFile(study.PACKAGE) as z:
        lanl=[study.checked_partition(z.read("dataset/"+p+".parquet"),study.LANL_SHA[p],labeled=True)
              for p in ("train","validation")]
    synth=[study.checked_partition(study.SYNTH/(p+".parquet"),study.SYN_SHA[p],labeled=True)
           for p in ("train","validation")]
    for tr,va in [lanl,synth]:
        study.ensure_after(tr,va)
    return {"lanl":lanl,"synthetic_enterprise":synth}


def train_net(enc,y,w,device):
    ids=np.arange(len(y))
    # All causal features are computed before batching. GPU performs only numeric training.
    dat=[torch.from_numpy(z).to(device) for z in enc.gather(ids)]
    yt=torch.as_tensor(y,dtype=torch.float32,device=device)
    wt=torch.as_tensor(w,dtype=torch.float32,device=device)
    models={}
    for arm in BASE[:2]:
        models[arm]=[]
        for seed in SEEDS:
            torch.manual_seed(seed)
            model=n.TemporalNet(enc.current.shape[1],arm=="tgnn").to(device)
            opt=torch.optim.AdamW(model.parameters(),lr=.001,weight_decay=.01)
            rng=np.random.default_rng(seed)
            for epoch in range(8):
                ordering=rng.permutation(len(y))
                for start in range(0,len(y),512):
                    batch=torch.as_tensor(ordering[start:start+512],device=device)
                    logits=model(*(a[batch] for a in dat))
                    loss=torch.nn.functional.binary_cross_entropy_with_logits(logits,yt[batch],weight=wt[batch])
                    opt.zero_grad(); loss.backward(); opt.step()
            models[arm].append(model.cpu().eval())
            print("finished",arm,seed,flush=True)
    return models


def score_base(models,enc,ids):
    d={a:np.mean([n.predict(m,enc,ids) for m in models[a]],axis=0) for a in BASE[:2]}
    coef,bias=models["logistic"]
    d["logistic"]=expit(enc.current[ids]@coef+bias)
    d["history_xgb"]=models["history_xgb"].predict_proba(study.tree_inputs(enc,ids,True))[:,1].astype(float)
    return d


def meta_x(d,arm):
    ks=("tgnn","history_xgb") if arm=="tgnn_xgb_stack" else ("history_xgb",)
    return np.column_stack([d[k] for k in ks])


def scored(models,voc,frame,start=0):
    enc=n.encode(frame.select(n.FIELDS),voc)
    base=score_base(models,enc,np.arange(start,len(frame)))
    return {**base,**{a:models[a].predict_proba(meta_x(base,a))[:,1].astype(float) for a in ARMS[4:]}}


def restore(path):
    meta=json.loads((path/"receipt.json").read_bytes())
    if any(n.sha(path/f)!=h for f,h in meta["files"].items()):
        raise ValueError("Changed frozen models")
    voc=n.Vocabulary(tuple(meta["vocab"]["auth"]),tuple(meta["vocab"]["logon"]))
    models={}
    for a in BASE[:2]:
        models[a]=[]
        for seed in SEEDS:
            model=n.TemporalNet(voc.width,a=="tgnn")
            with np.load(path/f"{a}-{seed}.npz",allow_pickle=False) as v:
                model.load_state_dict({k:torch.from_numpy(v[k]) for k in model.state_dict()})
            models[a].append(model.eval())
    with np.load(path/"logistic.npz",allow_pickle=False) as z:
        models["logistic"]=(z["coef"],float(z["bias"][0]))
    for a in ("history_xgb",*ARMS[4:]):
        m=XGBClassifier();m.load_model(path/(a+".ubj"));m.set_params(n_jobs=2);models[a]=m
    return models,voc,meta


def train(path,sites,device):
    names=list(sites); tr,va=zip(*sites.values()); v=shared_vocab(tr)
    y=[f["label"].to_numpy() for f in tr]; w=equal_mass(y,True); yy=np.concatenate(y)
    enc=block_encode(tr,v); ids=np.arange(len(yy))
    models=train_net(enc,yy,w,device)
    lr=LogisticRegression(max_iter=2000,tol=1e-8,C=1).fit(enc.current,yy,sample_weight=w)
    models["logistic"]=(lr.coef_.ravel(),lr.intercept_[0])
    models["history_xgb"]=XGBClassifier(**study.XGB).fit(study.tree_inputs(enc,ids,True),yy,sample_weight=w)
    del enc
    cuts=[halfway(f["timestamp"]) for f in va]
    base=[score_base(models,n.encode(study.stack_frames(t,f),v),np.arange(len(t),len(t)+len(f))) for t,f in zip(tr,va)]
    labels=[f["label"].to_numpy() for f in va]
    ymeta,ycut=split_stack(labels,cuts)
    heads={}; cut={}
    for a in BASE:
        heads[a],cut[a]=split_stack([d[a] for d in base],cuts)
    weights=equal_mass([a[:k] for a,k in zip(labels,cuts)],False)
    for a in ARMS[4:]:
        models[a]=XGBClassifier(**{**study.XGB,"n_estimators":64,"max_depth":2}).fit(meta_x(heads,a),ymeta,sample_weight=weights)
        cut[a]=models[a].predict_proba(meta_x(cut,a))[:,1].astype(float)
    rules={a:asdict(study.budget_rule(cut[a])) for a in ARMS}
    path.mkdir()
    for arm in BASE[:2]:
        for seed,m in zip(SEEDS,models[arm]):
            np.savez(path/f"{arm}-{seed}.npz",**{k:t.numpy() for k,t in m.state_dict().items()})
    np.savez(path/"logistic.npz",coef=lr.coef_.ravel(),bias=lr.intercept_)
    for a in ("history_xgb",*ARMS[4:]):
        models[a].save_model(path/(a+".ubj"))
    pl.DataFrame({"source":np.concatenate([[name]*(len(y)-k) for name,y,k in zip(names,labels,cuts)]),
                  "label":ycut,**cut}).write_parquet(path/"cutoff_validation.parquet")
    counts={name:{"train":len(t),"train_pos":int(yt.sum()),"meta":k,"meta_pos":int(yv[:k].sum()),
                  "calibration":len(f)-k,"calibration_pos":int(yv[k:].sum()),
                  "last_meta_second":int(f["timestamp"][k-1]),"first_calibration_second":int(f["timestamp"][k])}
            for name,t,f,yt,yv,k in zip(names,tr,va,y,labels,cuts)}
    dump(path/"receipt.json",{"vocab":asdict(v),"policy_sha256":PLAN_HASH,"rules":rules,"counts":counts,
         "training_sha256":n.sha(Path(__file__)),"input_sha256":{name:{k:(study.LANL_SHA if name=="lanl" else study.SYN_SHA)[k]
          for k in ("train","validation")} for name in names},"seeds":SEEDS,"device":str(device),
          "torch":str(torch.__version__),"python":platform.python_version(),"files":{p.name:n.sha(p) for p in sorted(path.iterdir())}})
    # Numerical round trip on calibration-only observations, before any held-out file is read.
    restored,vv,_=restore(path)
    for i,(t,f) in enumerate(zip(tr,va)):
        width=min(512,len(f)-cuts[i])
        zz=scored(restored,vv,study.stack_frames(t,f[:cuts[i]+width]),len(t)+cuts[i])
        off=sum(len(s)-k for s,k in zip(va[:i],cuts[:i]))
        for a in ARMS:
            prior=cut[a][off:off+width]
            rule=rules[a]; compare=np.greater_equal if rule["threshold_semantics"]=="inclusive" else np.greater
            if not np.allclose(zz[a],prior,rtol=0,atol=2e-7) or not np.array_equal(compare(prior,rule["threshold"]),compare(zz[a],rule["threshold"])):
                raise ValueError("Serialized model parity failure: "+a)
    print("verified",path,counts,flush=True)


def run(out):
    if n.sha(PLAN)!=PLAN_HASH or out.exists():
        raise ValueError("Changed protocol or output already exists")
    torch.set_num_threads(2);torch.use_deterministic_algorithms(True)
    device=torch.device("cuda" if torch.cuda.is_available() else "cpu")
    sites=partitions(); out.mkdir(parents=True)
    with threadpool_limits(2):
        train(out/"multi_source",sites,device)
        train(out/"lanl_only",{"lanl":sites["lanl"]},device)
    dump(out/"freeze.json",{"plan_sha256":PLAN_HASH,"training_script_sha256":n.sha(Path(__file__)),
                            "receipts":{p.name:n.sha(p/"receipt.json") for p in sorted(out.iterdir()) if p.is_dir()}})


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument("--out",type=Path,default=OUT)
    run(parser.parse_args().out)

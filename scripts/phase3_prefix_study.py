"""Re-fit matched path heads on one synthetic training seed; transfer to another.

Run from the project root: python -m scripts.phase3_prefix_study --out DIRECTORY
No external network, checkpoint mutation, or private telemetry.
"""
import argparse
import csv
import hashlib
import json
import struct
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryFile

import numpy as np
from latmove_tgn.phase3 import candidates as c

from scripts.continuity_features import CHANNELS, ROOT, atomic_id, features
CONFIG = ROOT / "configs/phase3/prefix-study.json"
DEST = ROOT / "results_final_delivery/phase3_prefix"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_split(dataset, digest, before=None, since=None, telemetry_only=False):
    p = ROOT / "data/scenarios" / dataset / "authchain.csv"
    if sha(p) != digest:
        raise ValueError("Unexpected synthetic fixture")
    with p.open(encoding="utf-8", newline="") as f:
        if telemetry_only:
            return [{k:r[k] for k in CHANNELS} for r in csv.DictReader(f)
                    if (before is None or int(r["timestamp"]) < before)
                    and (since is None or int(r["timestamp"]) >= since)]
        rows = list(csv.DictReader(f))
    selected, excluded = [], set()
    for row in rows:
        t = int(row["timestamp"])
        if (before is None or t < before) and (since is None or t >= since):
            selected.append(row)
        elif row["path_id"]:
            excluded.add(row["path_id"])
    if {r["path_id"] for r in selected} & excluded:
        raise ValueError("Incident crosses registered time boundary")
    return selected


def truth(rows, allowed, site):
    refs = defaultdict(list)
    for r in rows:
        if r["path_id"]:
            if r["technique"] not in allowed:
                raise ValueError("Unexpected family in restricted partition")
            refs[r["path_id"]].append(r)
    result = {}
    for incident, events in refs.items():
        events.sort(key=lambda r:int(r["path_order"]))
        if [int(r["path_order"]) for r in events] != list(range(1, len(events)+1)) or len(events)<2:
            raise ValueError("Invalid order in reference")
        if any(a["destination_host"]!=b["source_host"] or int(a["timestamp"])>=int(b["timestamp"])
               for a,b in zip(events,events[1:])):
            raise ValueError("Reference is not a directed chronological path")
        if all({"0":False,"1":True}[r["success"]] for r in events):
            pair = tuple(atomic_id(site,r["event_id"]) for r in events[:2])
            if pair in result:
                raise ValueError("Two references share one prefix, need adjudication")
            result[pair] = (incident,events[0]["technique"])
    if result and {f for _,f in result.values()} != allowed:
        # Unit examples can use a singleton allowed set.
        raise ValueError("Entire expected family missing from successful references")
    return result


def prep(rows, site, policy, models, vocab):
    import polars as pl
    from scripts import multisite_training as fit
    telemetry = sorted([dict(event_id=atomic_id(site,r["event_id"]),timestamp=int(r["timestamp"]),
        source_host=r["source_host"], destination_host=r["destination_host"],
        authentication_type=r["authentication_type"], logon_type=r["logon_type"],
        success={"0":False,"1":True}[r["success"]]) for r in rows],key=lambda r:(r["timestamp"],r["event_id"]))
    edges = [c.Edge(site,r["event_id"],r["source_host"],r["destination_host"],r["timestamp"],r["timestamp"],
                    "auth_success" if r["success"] else "auth_failure") for r in telemetry]
    preds = fit.scored(models,vocab,pl.DataFrame(telemetry))
    inventory = c.propose(edges,policy)
    mat = features(edges, inventory.paths, c.rarity_scores(edges),preds["history_xgb"],preds["tgnn"])
    keys = [tuple(edges[i].event_id for i in p.indices) for p in inventory.paths]
    return edges, inventory.paths, mat, keys


def save_csv(filename, rows):
    with filename.open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def run(out):
    import torch
    from sklearn.metrics import average_precision_score
    from xgboost import XGBClassifier
    from scripts import multisite_training as fit
    cfg=json.loads(CONFIG.read_bytes())
    torch.set_num_threads(2)
    if set(cfg["training_families"]) & set(cfg["evaluation_families"]):
        raise ValueError("Overlapping families")
    bundle=fit.OUT/"multi_source"
    if sha(bundle/"receipt.json")!="cb391c53052fadfeb568132ac510b7784348867347bb6a7be802c6ad82e070ef":
        raise ValueError("Frozen multisource bundle receipt changed")
    models,voc,_=fit.restore(bundle)
    policy=c.Policy(beam=cfg["beam"],max_gap=cfg["gap_seconds"],max_hops=cfg["max_hops"])
    train=read_split("authchain",cfg["development_sha256"],before=cfg["development_before"])
    _,_,x,train_keys=prep(train,"authchain",policy,models,voc)
    train_ref=truth(train,set(cfg["training_families"]),"authchain")
    y=np.array([k in train_ref for k in train_keys],dtype=int)
    if np.unique(y).tolist()!=[0,1]:
        raise ValueError("Insufficient classes to fit both heads")
    heads=[XGBClassifier(**cfg["tree"]).fit(a,y) for a in x]
    test=read_split("authchain-v2",cfg["evaluation_sha256"],since=cfg["evaluation_from"],telemetry_only=True)
    edges,paths,x,keys=prep(test,"authchain-v2",policy,models,voc)
    capture_end=json.loads((ROOT/"data/scenarios/authchain-v2/authchain_manifest.json").read_bytes())["end_time"]
    shifts=list(range(cfg["evaluation_from"]//c.SHIFT*c.SHIFT,capture_end,c.SHIFT))
    scores=[h.predict_proba(a)[:,1] for h,a in zip(heads,x)]
    rankings=[c.rank_candidates(edges,paths,s,shifts,cfg["reviews_per_8h"]) for s in scores]
    # Seal candidate-to-score AND queue identities before the separate reference-bearing read.
    # This is code-level separation on a previously used synthetic fixture, not independent custody.
    with TemporaryFile("w+b") as ledger:
        for pair,s1,s2 in zip(keys,*scores):
            ledger.write(bytes.fromhex(pair[0])+bytes.fromhex(pair[1])+struct.pack("<ff",s1,s2))
        for ranking in rankings:
            for row in ranking.ranked:
                if row.reviewed: ledger.write(bytes.fromhex(row.path.candidate_id)+struct.pack("<ii",row.shift_start,row.rank))
        ledger.seek(0)
        before_truth_sha256=hashlib.file_digest(ledger,"sha256").hexdigest()
    ref_rows=read_split("authchain-v2",cfg["evaluation_sha256"],since=cfg["evaluation_from"])
    refs=truth(ref_rows,set(cfg["evaluation_families"]),"authchain-v2")
    labels=np.array([k in refs for k in keys],dtype=int)
    score_rows=[]; strata=[]
    for name,score,ranking in zip(cfg["arms"],scores,rankings):
        reviewed=[r.path for r in ranking.ranked if r.reviewed]
        found={tuple(edges[i].event_id for i in p.indices) for p in reviewed} & set(refs)
        score_rows.append(dict(arm=name,incident_prefixes=len(refs),available_exact_prefixes=int(labels.sum()),
            candidates=len(keys),candidate_ap=round(float(average_precision_score(labels,score)),8),
            budget_per_8h=cfg["reviews_per_8h"],shifts=len(shifts),reviewed=len(reviewed),
            exact_prefix_hits=len(found),prefix_recall=round(len(found)/len(refs),8)))
        for family in cfg["evaluation_families"]:
            group={k for k,v in refs.items() if v[1]==family}
            strata.append(dict(arm=name,family=family,references=len(group),available=len(set(keys)&group),
                               reviewed_hits=len(found&group)))
    out.mkdir(parents=True,exist_ok=True)
    save_csv(out/"comparison.csv",score_rows); save_csv(out/"family_counts.csv",strata)
    report=dict(design=cfg["design"],limits=cfg["claim"],policy_sha256=sha(CONFIG),
        frozen_models_receipt_sha256=sha(bundle/"receipt.json"),inputs_sha256=[cfg["development_sha256"],cfg["evaluation_sha256"]],
        training_events=len(train),training_candidates=len(train_keys),training_positive_candidates=int(y.sum()),
        training_reference_prefixes=len(train_ref),evaluation_events=len(test),training_seed=2026,evaluation_seed=2027,
        prediction_and_queue_before_target_join_sha256=before_truth_sha256,
        candidate_prevalence=float(labels.mean()),cut_boundary_ties={name:r.workload for name,r in zip(cfg["arms"],rankings)},
        serialized_heads_sha256=[hashlib.sha256(h.get_booster().save_raw(raw_format="ubj")).hexdigest() for h in heads],
        prediction_sha256=[hashlib.sha256(np.asarray(s,dtype="<f4").tobytes()).hexdigest() for s in scores])
    (out/"receipt.json").write_text(json.dumps(report,indent=2,sort_keys=True)+"\n",encoding="utf-8")
    print(json.dumps(score_rows))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument("--out",type=Path,default=DEST)
    run(parser.parse_args().out)

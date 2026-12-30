"""Frozen, offline first-hop and exact path comparison. Run python -m scripts.blind_multihost."""
from __future__ import annotations

import argparse
from bisect import bisect_left, bisect_right
from collections import defaultdict
import csv
import hashlib
import importlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = ROOT / "docs/superpowers/plans/2026-11-25-blind-multihost.md"
PROTOCOL_SHA = "c6eb37e22459e70b8e5ce87d30c45e9184e1c72e378a6de71f319097974fad46"
ADDENDUM = PROTOCOL.with_name("2026-11-25-blind-observability-addendum.md")
ADDENDUM_SHA = "608ac5ebd0cf7b9508b77b1d5c22d11f04d636d0d3fe34ab202ed665301c55c4"
WEIGHTS_RECEIPT = "cb391c53052fadfeb568132ac510b7784348867347bb6a7be802c6ad82e070ef"
OUT = ROOT / "results_final_delivery/blind_multihost_v1"
ARMS = ("history_xgb", "tgnn", "tgnn_xgb_stack")
ADAPTERS = {"authchain_v2_control": ("blind_fixture_adapter","load"),
            "picodomain": ("blind_pico_adapter","load"), "picodomain_transport": ("blind_pico_adapter","load_transport")}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def pack(obj):
    return (json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False)+"\n").encode()


def proposals(events, scores, threshold, inclusive, policy, path_limit=None):
    """Never sees references. All paths are proposed from the selected background+signal stream."""
    if policy not in ("one_percent", "frozen") or len(events) != len(scores) or not all(map(math.isfinite,scores)):
        raise ValueError("Invalid operating point or scores")
    n=len(events)
    ties=[digest(str(r["event_id"]).encode()) for r in events]
    if len(set(ties))!=n or any(events[i]["timestamp"]>events[i+1]["timestamp"] for i in range(n-1)):
        raise ValueError("Expected unique event IDs and ordered observations")
    eligible=[i for i,r in enumerate(events) if r["success"] and r["source_host"]!=r["destination_host"]]
    budget=(len(eligible)+99)//100
    limit=budget if path_limit is None else path_limit
    ranked=sorted(eligible,key=lambda i:(-scores[i],ties[i]))
    ids=ranked[:budget] if policy=="one_percent" else [
        i for i in ranked if scores[i]>threshold or (inclusive and scores[i]==threshold)]
    cut=scores[ranked[budget-1]] if budget else None
    audit={"eligible_events":len(eligible),"review_budget":budget,"boundary_ties":sum(1 for i in ranked if scores[i]==cut),
           "chosen_at_boundary":sum(1 for i in ranked[:budget] if scores[i]==cut),"event_alerts":len(ids)}
    if policy=="frozen":
        audit.update(boundary_ties=None,chosen_at_boundary=None)
    def key(p):
        return (-min(scores[i] for i in p),-sum(scores[i] for i in p)/len(p),tuple(ties[i] for i in p))
    ending=defaultdict(list)
    pool=[]
    for i in sorted(ids,key=lambda i:(events[i]["timestamp"],ties[i])):
        r=events[i]; t=r["timestamp"]; u=r["source_host"]; v=r["destination_host"]
        # Prune expiring histories independently of the model and any labels.
        recent=[p for p in ending[u] if t-events[p[-1]]["timestamp"]<=86400]
        ending[u]=recent
        by_length=defaultdict(list)
        for p in recent:
            if len(p)>=6 or events[p[-1]]["timestamp"]>=t:
                continue
            if v==events[p[0]]["source_host"] or any(events[j]["destination_host"]==v for j in p):
                continue
            by_length[len(p)+1].append(p+(i,))
        ending[v].append((i,))
        for opts in by_length.values():
            retained=sorted(opts,key=key)[:4]
            ending[v].extend(retained)
            pool.extend(retained)
    shortlist=sorted(pool,key=key)[:limit]
    audit.update(generated_paths=len(pool),path_reviews=len(shortlist))
    return ids,shortlist,audit


def _one_to_one(edges):
    # Augmenting paths: distinct proposals for distinct references, including colliding intervals.
    owner={}
    def visit(ref,seen):
        for j in edges[ref]:
            if j in seen:
                continue
            seen.add(j)
            if j not in owner or visit(owner[j],seen):
                owner[j]=ref
                return True
        return False
    for ref in sorted(edges):
        visit(ref,set())
    return sorted(owner.values())


def evaluate(events, references, alerts, paths):
    by_edge=defaultdict(list)
    for i,e in enumerate(events):
        if e["success"] and e["source_host"]!=e["destination_host"]:
            by_edge[e["source_host"],e["destination_host"]].append(i)
    first={}; full={}; all_visible=0; first_visible=0; excluded=0; detail=[]
    seen=set()
    for ref in references:
        pid=ref["path_id"]; hops=ref["hops"]
        if pid in seen or len(hops)<2 or any(h["start"]>h["end"] for h in hops) or any(
                a["destination_host"]!=b["source_host"] or a["start"]>b["end"] for a,b in zip(hops,hops[1:])):
            raise ValueError("Reference IDs must be unique; references must be ordered, contiguous multi-hop paths")
        seen.add(pid)
        if any(h.get("success", True) is False for h in hops):
            excluded+=1
            continue
        matches=[{i for i in by_edge[h["source_host"],h["destination_host"]]
                     if h["start"]<=events[i]["timestamp"]<=h["end"] and
                     ("event_id" not in h or events[i]["event_id"]==h["event_id"])} for h in hops]
        first_visible+=bool(matches[0]); all_visible+=all(matches)
        first[pid]=[i for i in alerts if i in matches[0]]
        full[pid]=[j for j,p in enumerate(paths) if len(p)==len(matches) and all(i in m for i,m in zip(p,matches))]
        detail.append({"path_id":pid,"evidence_counts":[len(m) for m in matches],
                       "alerted_evidence_counts":[len(m.intersection(alerts)) for m in matches],
                       "matching_full_proposals":len(full[pid])})
    first_hits=_one_to_one(first); full_hits=_one_to_one(full); n=len(first)
    return dict(references=n,excluded_failed=excluded,first_hops_observable=first_visible,
                all_hops_observable=all_visible,first_hits=len(first_hits),full_hits=len(full_hits),
                first_recall=len(first_hits)/n if n else None,full_recall=len(full_hits)/n if n else None,
                unmatched_path_reviews=len(paths)-len(full_hits), first_matched=first_hits,
                full_matched=full_hits,detail=detail)


def hop_ranks(events,references,scores):
    by_pair=defaultdict(list); vals=[]
    for i,e in enumerate(events):
        if e["success"] and e["source_host"]!=e["destination_host"]:
            by_pair[e["source_host"],e["destination_host"]].append(i)
            vals.append(float(scores[i]))
    vals.sort();n=len(vals);rows=[]
    for ref in references:
        if any(h.get("success",True) is False for h in ref["hops"]):
            continue
        for j,h in enumerate(ref["hops"],1):
            obs=[i for i in by_pair[h["source_host"],h["destination_host"]] if h["start"]<=events[i]["timestamp"]<=h["end"]
                 and ("event_id" not in h or events[i]["event_id"]==h["event_id"])]
            top=max((float(scores[i]) for i in obs),default=None)
            rows.append({"path_id":ref["path_id"],"hop":j,"candidates":len(obs),"eligible_events":n,
                         "best_rank_low":None if not obs else n-bisect_right(vals,top)+1,
                         "best_rank_high":None if not obs else n-bisect_left(vals,top)})
    return rows


def run(dataset, output=OUT):
    import polars as pl
    import torch
    from scripts import multisite_training as fit
    weight_dir=fit.OUT/"multi_source"
    if (digest(PROTOCOL.read_bytes())!=PROTOCOL_SHA or digest(ADDENDUM.read_bytes())!=ADDENDUM_SHA
            or digest((weight_dir/"receipt.json").read_bytes())!=WEIGHTS_RECEIPT):
        raise ValueError("Frozen protocol or model receipt changed")
    module, loader=ADAPTERS[dataset]
    adapter=importlib.import_module("scripts."+module)
    events, refs=getattr(adapter,loader)()
    events=sorted(events,key=lambda e:(e["timestamp"],str(e["event_id"])))
    out=Path(output)/dataset;out.mkdir(parents=True,exist_ok=True)
    torch.set_num_threads(2)
    models,voc,meta=fit.restore(weight_dir)
    frame=pl.DataFrame(events).select("event_id",*fit.n.FIELDS)
    pred=fit.scored(models,voc,frame.select(fit.n.FIELDS))
    scored=frame.with_columns(*(pl.Series(a,pred[a]) for a in ARMS))
    scored.write_parquet(out/"event_scores.parquet")
    selections={}; common=[]
    for a in ARMS:
        rule=meta["rules"][a]
        for policy in ("frozen","one_percent"):
            alerts,paths,audit=proposals(events,pred[a],rule["threshold"],rule["threshold_semantics"]=="inclusive",policy)
            selections[a+"/"+policy]={"event_alert_row_indices":alerts,"path_row_indices":paths,**audit}
            common.append((a,policy,audit,alerts,paths))
    # Seal prediction output before opening the truth to the evaluator. Row indices refer to event_scores.
    predfile=out/"proposals.json";predfile.write_bytes(pack(selections))
    receipt={"dataset":dataset,"protocol_sha256":PROTOCOL_SHA,"addendum_sha256":ADDENDUM_SHA,"model_receipt_sha256":WEIGHTS_RECEIPT,
             "adapter_sha256":digest(Path(adapter.__file__).read_bytes()),"scorer_sha256":digest(Path(__file__).read_bytes()),
             "event_scores_sha256":digest((out/"event_scores.parquet").read_bytes()),
             "proposals_sha256":digest(predfile.read_bytes()),"cold_state":True,
             "events":len(events),"hosts":len(set(frame["source_host"])|set(frame["destination_host"]))}
    (out/"prediction_receipt.json").write_bytes(pack(receipt))
    report=[]; details={}
    for a,policy,audit,alerts,paths in common:
        d=evaluate(events,refs,alerts,paths)
        details[a+"/"+policy]={k:d.pop(k) for k in ("full_matched","first_matched","detail")}
        report.append({"dataset":dataset,"model":a,"policy":policy,**audit,**d})
    with (out/"comparison.csv").open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=list(report[0]));w.writeheader();w.writerows(report)
    (out/"truth_audit.json").write_bytes(pack({"truth_sha256":digest(pack(refs)),"references":refs,"matches":details}))
    rank_rows=[{"dataset":dataset,"model":arm,**row} for arm in ARMS for row in hop_ranks(events,refs,pred[arm])]
    if rank_rows:
        with (out/"hop_ranks.csv").open("w",newline="",encoding="utf-8") as f:
            w=csv.DictWriter(f,fieldnames=list(rank_rows[0]));w.writeheader();w.writerows(rank_rows)
    return report


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("datasets",nargs="+",choices=ADAPTERS)
    ap.add_argument("--out",type=Path,default=OUT)
    args=ap.parse_args()
    for name in args.datasets:
        for r in run(name,args.out):
            print(name,r["model"],r["policy"],"first/full/out of",r["first_hits"],r["full_hits"],r["references"])

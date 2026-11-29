"""Readout of frozen LANL arms applied to independent Unraveled capture-host streams."""
import argparse
import csv
import json
from pathlib import Path

import numpy as np
import polars as pl
import torch
from sklearn.metrics import average_precision_score, roc_auc_score
from threadpoolctl import threadpool_limits

from .adapter import COLS, PRIVATE, ROOT, digest

TARGET=ROOT/"results_final_delivery"/"unraveled_shadow_v1"


def metrics(labels,scores,flags):
    y=np.asarray(labels)
    if not np.isin(y,[0,1]).all() or set(scores)!=set(flags):
        raise ValueError("label or prediction contract")
    out={}
    for k,s in scores.items():
        s=np.asarray(s)
        f=np.asarray(flags[k])
        if s.shape!=y.shape or f.shape!=y.shape or f.dtype!=np.bool_ or not np.isfinite(s).all():
            raise ValueError("bad predictions")
        binary=bool(np.any(y==1) and np.any(y==0))
        best=float(np.max(s[y==1])) if np.any(y==1) else None
        out[k]=dict(average_precision=float(average_precision_score(y,s)) if binary else None,
            roc_auc=float(roc_auc_score(y,s)) if binary else None,
            flagged=int(f.sum()),flagged_positive=int(f[y==1].sum()),flagged_reference=int(f[y==0].sum()),
            best_positive_rank_low=int((s>best).sum())+1 if best is not None else None,
            best_positive_rank_high=int((s>=best).sum()) if best is not None else None)
    for m in out.values():
        ap=m["average_precision"]
        m["competition_rank_by_ap"]=None if ap is None else 1+sum(
            q["average_precision"]>ap+1e-12 for q in out.values())
    return out


def summary(f,arms):
    y=f["label"].to_numpy()
    return dict(events=f.height,positives=int(y.sum()),reference=f.height-int(y.sum()),
        positive_prevalence=float(y.mean()) if len(y) else None,
        unique_hosts=len(set(f["source_host"].to_list())|set(f["destination_host"].to_list())),
        arms=metrics(y,{k:f[k].to_numpy() for k in arms},{k:f["flag_"+k].to_numpy() for k in arms}))


def evaluate(expected,partial=False):
    from scripts import frozen_shadow_models as models
    from .partial import OUTPUT
    private=OUTPUT if partial else PRIVATE
    if TARGET.exists():
        raise FileExistsError("a release exists; refusing to rescore")
    ipath=private/"intake.json"
    if digest(ipath.read_bytes())!=expected:
        raise ValueError("intake manifest differs from expected SHA-256")
    intake=json.loads(ipath.read_bytes())
    pp=private/"events.parquet"
    if digest(pp.read_bytes())!=intake["normalized_parquet_sha256"]:
        raise ValueError("input parquet changed")
    data=pl.read_parquet(pp)
    torch.set_num_threads(2)
    torch.use_deterministic_algorithms(True)
    cached=[]
    arms=None
    with threadpool_limits(2):
        for c in intake["cohorts"]:
            part=data.filter(pl.col("cohort")==c["cohort"])
            assert part.height==c["events"] and part["timestamp"].is_sorted()
            if not len(part):
                continue
            s,flags=models.score_frame(part.select(COLS))
            arms=list(s)
            cached.append(part.with_columns(*[pl.Series(k,v) for k,v in s.items()],
                *[pl.Series("flag_"+k,v) for k,v in flags.items()]))
    pred=pl.concat(cached)
    if pred.height!=intake["total_events"] or pred["label"].sum()!=intake["positives"]:
        raise ValueError("scored population mismatch")
    loop=pl.col("source_host")==pl.col("destination_host")
    addr=pl.col("source_evidence")=="explicit_address"
    scopes={"all":pred,"nonloop":pred.filter(~loop&addr),"loop":pred.filter(loop),
            "unequal_tokens":pred.filter(~loop),"source_kind_unresolved":pred.filter(~loop&~addr)}
    for os in ("SSH","Windows"):
        scopes[os]=pred.filter(pl.col("cohort").str.starts_with(os))
    for c in intake["cohorts"]:
        scopes[c["cohort"]]=pred.filter(pl.col("cohort")==c["cohort"])
    report=dict(target="Publisher Stage=Lateral Movement; all other nonmissing, nonsentinel stages are reference.",
        release_scope=intake.get("release_scope","all_14_canonical_files"),
        ranking="Event average precision descending, competition ranks; absolute AP tie tolerance 1e-12.",
        class_policy="AP/AUC null for zero positives OR zero references. Flags still reported.",
        graph_scope="Cold, within one capture host at a time; clock offsets undocumented. Not a reconstructed global network.",
        model_receipt_sha256=models.SOURCE_RECEIPT,controls_receipt_sha256=digest((models.CONTROLS/"receipt.json").read_bytes()),
        scoring_helper_sha256=digest(Path(models.__file__).read_bytes()),
        adapter_sha256=digest(Path(__file__).with_name("adapter.py").read_bytes()),
        readout_sha256=digest(Path(__file__).read_bytes()),intake_sha256=expected,
        results={name:summary(f,arms) for name,f in scopes.items()})
    # Persist row-aligned scores privately for reproducibility checks, not inside shareable release.
    pred.write_parquet(private/"predictions.parquet")
    report["private_predictions_sha256"]=digest((private/"predictions.parquet").read_bytes())
    TARGET.mkdir()
    (TARGET/"intake.json").write_bytes(ipath.read_bytes())
    ledger=pred.select("cohort",loop.alias("loop"),addr.alias("resolved_address"),"label",*arms)
    # Do not accidentally publish chronology or raw event/host identity through row order.
    ledger.sort(ledger.columns).write_parquet(TARGET/"score_ledger.parquet")
    report["score_ledger_sha256"]=digest((TARGET/"score_ledger.parquet").read_bytes())
    (TARGET/"metrics.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf8")
    with (TARGET/"comparison.csv").open("w",encoding="utf8",newline="") as fh:
        writer=csv.writer(fh)
        writer.writerow("scope arm rank average_precision events positives alerts matches unmatched misses".split())
        for scope,d in report["results"].items():
            for arm,m in d["arms"].items():
                writer.writerow([scope,arm,m["competition_rank_by_ap"],m["average_precision"],d["events"],
                    d["positives"],m["flagged"],m["flagged_positive"],m["flagged_reference"],
                    d["positives"]-m["flagged_positive"]])
    for key in ("all","nonloop","loop","SSH","Windows"):
        d=report["results"][key]
        print(key,d["events"],d["positives"],
              {k:(v["average_precision"],v["competition_rank_by_ap"],v["flagged_positive"],v["flagged"]) for k,v in d["arms"].items()})


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--expect-intake-sha256",required=True)
    p.add_argument("--partial",action="store_true")
    args=p.parse_args()
    evaluate(args.expect_intake_sha256,args.partial)

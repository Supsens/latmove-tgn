"""Assemble an offline transfer scorecard from digest-pinned, independently scored releases."""
import argparse
import csv
import json
import math
from pathlib import Path

import polars as pl
from scripts.shadow_publication import ARMS, digest, measures

ARCHIVE = Path(__file__).resolve().parents[1] / "results_final_delivery"
SPEC = Path(__file__).with_name("assets") / "fresh_auth_sources.json"
COUNTS = ("events","positives","alerts","matches","unmatched","misses")


def verified_rows(records):
    data = [dict(r) for r in records]
    if len(data)!=len(ARMS) or {r["arm"] for r in data}!=set(ARMS):
        raise ValueError("Each comparison needs exactly the five frozen arms")
    for r in data:
        r.update({k:int(r[k]) for k in COUNTS})
        n,p,a,h,u,m = (r[k] for k in COUNTS)
        v = float(r["average_precision"])
        if (min(n,p,a,h,u,m)<0 or not 0<p<n or a>n or u>n-p or a!=h+u or p!=m+h
                or not math.isfinite(v) or not 0<=v<=1):
            raise ValueError("Inconsistent cohort, confusion counts or AP")
        r["average_precision"] = v
    if len({(r["events"],r["positives"]) for r in data})!=1:
        raise ValueError("Arms evaluated on different populations")
    for r in data:
        rank = 1 + sum(s["average_precision"]>r["average_precision"]+1e-12 for s in data)
        if r.get("rank") not in (None,"") and int(r["rank"])!=rank:
            raise ValueError("Source rank disagrees with tied-group competition rank")
        r["rank"] = rank
    return data


def write(path,rows):
    with path.open("w",encoding="utf-8",newline="") as fp:
        wr=csv.DictWriter(fp,fieldnames=rows[0],lineterminator="\n")
        wr.writeheader()
        wr.writerows(rows)


def build(out):
    if out.exists():
        raise FileExistsError(out)
    sources=json.loads(SPEC.read_bytes())
    inputs={"release_spec":digest(SPEC)}
    ranking=[]
    coverage=[]
    workloads=[]
    for source in sources:
        directory=ARCHIVE/source["dir"]
        for file,h in source["pins"].items():
            if digest(directory/file)!=h:
                raise ValueError("Changed external corpus evidence: "+file)
            inputs[source["dir"]+"/"+file]=h
        if "table" in source:
            with (directory/source["table"]).open(encoding="utf-8-sig",newline="") as f:
                data=list(csv.DictReader(f))
        for cohort in source["cohorts"]:
            meta={k:cohort[k] for k in ("cohort","endpoint","status","eligible","positives","basis")}
            coverage.append({"source":source["source"], **meta, "reference":source["reference"]})
            if "workload_receipt" in cohort:
                record=json.loads((directory/cohort["workload_receipt"]).read_bytes())
                if record["eligible_events"]!=meta["eligible"] or not 0<record["scored"]<=meta["eligible"]:
                    raise ValueError("Workload evidence does not match admitted count")
                flags=record["threshold_flags"]
                if set(flags)!=set(ARMS) or any(not (0<=v<=record["scored"]) for v in flags.values()):
                    raise ValueError("Invalid site workload")
                workloads.extend({"source":source["source"],"cohort":meta["cohort"],"arm":a,
                                  "eligible":meta["eligible"],"scored":record["scored"],"alerts":flags[a]} for a in ARMS)
            if meta["status"]!="ranked":
                continue
            selected=[r for r in data if all(r[k]==v for k,v in cohort.get("filter",{}).items())]
            mapped=[{k:r[source.get("map",{}).get(k,k)] for k in (*COUNTS,"arm","average_precision")}
                    | {"rank":r.get("rank")} for r in selected]
            for row in verified_rows(mapped):
                if (row["events"],row["positives"])!=(meta["eligible"],meta["positives"]):
                    raise ValueError("Unexpected ranked cohort population")
                if source.get("score_ledger"):
                    ledger=pl.read_parquet(directory/source["score_ledger"])
                    scope=meta["cohort"]
                    if "resolved_address" in ledger.columns:
                        if scope=="nonloop":
                            ledger=ledger.filter(~pl.col("loop") & pl.col("resolved_address"))
                        elif scope=="loop":
                            ledger=ledger.filter(pl.col("loop"))
                        elif scope=="unequal_tokens":
                            ledger=ledger.filter(~pl.col("loop"))
                        elif scope=="source_kind_unresolved":
                            ledger=ledger.filter(~pl.col("loop") & ~pl.col("resolved_address"))
                        elif scope in ("SSH","Windows"):
                            ledger=ledger.filter(pl.col("cohort").str.starts_with(scope))
                        elif scope!="all":
                            ledger=ledger.filter(pl.col("cohort")==scope)
                    elif "cohort" in ledger.columns and scope!="pooled":
                        ledger=ledger.filter(pl.col("cohort")==scope)
                    arm=row["arm"]
                    rules=json.loads((ARCHIVE/"supervised_temporal_shadow_v1/rules.json").read_bytes())[arm]
                    m=measures(ledger["label"],ledger[arm],rules["threshold"],rules["threshold_semantics"])
                    if (any(row[k]!=m[k] for k in COUNTS)
                            or abs(row["average_precision"]-m["average_precision"])>1e-12):
                        raise ValueError("Independent event rescore disagrees with release")
                ranking.append({"source":source["source"],"cohort":meta["cohort"],
                                "endpoint":meta["endpoint"],"arm":row["arm"],
                                "rank":row["rank"],"average_precision":row["average_precision"],
                                **{k:row[k] for k in COUNTS}})
    out.mkdir(parents=True,exist_ok=False)
    write(out/"ranking.csv",ranking)
    write(out/"coverage.csv",coverage)
    if workloads:
        write(out/"workload.csv",workloads)
    rec={"schema":"fresh-corpus-release/v1","input_sha256":inputs,
         "output_sha256":{p.name:digest(p) for p in sorted(out.glob("*.csv"))}}
    (out/"receipt.json").write_text(json.dumps(rec,sort_keys=True,indent=2),encoding="utf-8")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",required=True,type=Path)
    build(p.parse_args().out)

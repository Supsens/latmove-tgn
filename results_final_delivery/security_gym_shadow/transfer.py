"""Read only decision fields from the pinned Security-Gym SSH capture; publish aggregates."""
import argparse
import hashlib
import ipaddress
import json
import shutil
import sqlite3
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import polars as pl
import pyarrow as pa
from sklearn.metrics import average_precision_score

from results_final_delivery.supervised_temporal_shadow.network import FIELDS, sha

HERE=Path(__file__).resolve().parent
OUT=HERE.parent/"security_gym_shadow_v1"
SIZE=163895433
MD5="338a73eced346420ceea1eab9b3cce94"
PROTOCOL_SHA="6e6ee035f2040c3a6d35ba7ea72c3b32219cc9332fb8d201b4f168a5b01aa7e8"
METHODS=("password","publickey","keyboard-interactive","keyboard-interactive/pam","none","hostbased","gssapi-with-mic")


def eligible(db):
    # Keep raw_line inside SQLite: no log line or username is returned by these queries.
    tests = {out: " OR ".join("decision LIKE '"+out+" "+method+" for %'" for method in METHODS)
             for out in ("accepted","failed")}
    query=f"""WITH auth AS (
        SELECT id,timestamp,src_ip,is_malicious,campaign_id,lower(raw_line) AS txt
        FROM events WHERE source='auth_log'),
        ssh AS (SELECT *,substr(txt,instr(txt,'sshd')) AS process FROM auth WHERE instr(txt,'sshd')>0),
        messages AS (SELECT *,CASE WHEN process LIKE 'sshd: %' THEN substr(process,7)
           WHEN process LIKE 'sshd[%]: %' THEN substr(process,instr(process,']: ')+3)
           ELSE '' END AS decision FROM ssh),
        classified AS (SELECT id,timestamp,src_ip,is_malicious,campaign_id,
           CASE WHEN {tests['accepted']} THEN 1 WHEN {tests['failed']} THEN 0 END AS outcome FROM messages)
        SELECT id,timestamp,src_ip,is_malicious,campaign_id,outcome FROM classified
        WHERE outcome IS NOT NULL ORDER BY timestamp,id"""
    n=db.execute("SELECT COUNT(*) FROM events WHERE source='auth_log'").fetchone()[0]
    counts=dict(auth_log_rows=n, unknown_decision=n, missing_or_invalid_source=0, invalid_label=0, eligible=0)
    rows,labels,campaigns=[],[],[]
    cache={}
    def host(ip):
        return cache.setdefault(ip,hashlib.sha256(("securitygym:host:"+ip).encode()).hexdigest())
    target=host("192.168.2.201")
    for _,time,src,y,campaign,success in db.execute(query):
        counts["unknown_decision"]-=1
        try:
            ip=str(ipaddress.ip_address(src))
        except ValueError:
            counts["missing_or_invalid_source"]+=1
            continue
        if y not in (0,1):
            counts["invalid_label"]+=1
            continue
        dt=datetime.fromisoformat(time)
        # The frozen dataset schema defines the timestamp as UTC, even if offset is omitted.
        if dt.tzinfo is None:
            dt=dt.replace(tzinfo=timezone.utc)
        rows.append((int(dt.timestamp()),host(ip),target,"SSH","Network",bool(success)))
        labels.append(y)
        campaigns.append(campaign)
    counts["eligible"]=len(rows)
    if not rows:
        raise ValueError(f"No eligible auth decisions: {counts}")
    f=pl.DataFrame(rows,schema=list(FIELDS),orient="row")
    order=np.argsort(f["timestamp"].to_numpy(),kind="stable")
    return f[order], np.array(labels,dtype=np.uint8)[order], np.array(campaigns,dtype=object)[order], counts


def summarize(y,campaigns,scores,flags):
    truth=y==1
    if (len(scores)!=len(y) or len(flags)!=len(y) or not np.isfinite(scores).all()
            or np.any((scores<0)|(scores>1)) or flags.dtype!=np.bool_):
        raise ValueError("Unexpected frozen-model output")
    _,ties=np.unique(scores,return_counts=True)
    tp=int((flags&truth).sum())
    a,p=int(flags.sum()),int(truth.sum())
    return dict(events=len(y),positives=p,prevalence=p/len(y),
                average_precision=float(average_precision_score(y,scores)) if p else None,
                alerts=a,matches=tp,unmatched=a-tp,misses=p-tp,precision=tp/a if a else None,
                recall=tp/p if p else None,distinct_scores=len(ties),largest_tie=int(ties.max()),
                campaigns=len({c for c in campaigns[truth] if c is not None}),
                campaigns_matched=len({c for c in campaigns[truth&flags] if c is not None}))


def run(compressed,out):
    from scripts.frozen_shadow_models import CONTROLS, TRIAL, checked_source, ranks, score_frame
    if out.exists():
        raise FileExistsError("Choose a new result directory")
    if sha(HERE/"PROTOCOL.md")!=PROTOCOL_SHA:
        raise ValueError("Protocol differs from the pre-scoring version")
    with compressed.open("rb") as handle:
        if compressed.stat().st_size!=SIZE or hashlib.file_digest(handle,"md5").hexdigest()!=MD5:
            raise ValueError("Publisher size/digest mismatch")
    rules=checked_source()
    with tempfile.TemporaryDirectory(prefix="securitygym-capture-") as tmp:
        dbfile=Path(tmp)/"capture.db"
        with pa.input_stream(str(compressed),compression="zstd") as z,dbfile.open("xb") as dst:
            while chunk:=z.read(8*1024*1024):
                if dst.tell()+len(chunk)>2_100_000_000:
                    raise ValueError("Decompressed size exceeds expected limit")
                dst.write(chunk)
        db_digest=sha(dbfile)
        db_size=dbfile.stat().st_size
        db=sqlite3.connect(dbfile.resolve().as_uri()+"?mode=ro&immutable=1",uri=True)
        try:
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("PRAGMA query_only=ON")
            if db.execute("SELECT type FROM sqlite_schema WHERE name='events'").fetchone()!=("table",):
                raise ValueError("Expected the publisher's physical event table")
            frame,y,campaigns,counts=eligible(db)
        finally:
            db.close()
    import torch
    torch.set_num_threads(2)
    scores,flags=score_frame(frame)
    if set(scores)!=set(rules) or set(flags)!=set(rules):
        raise ValueError("Missing frozen comparison arm")
    rows=[dict(arm=k,**summarize(y,campaigns,scores[k],flags[k])) for k in rules]
    ranks_by_arm=ranks({r["arm"]:r["average_precision"] for r in rows})
    for row in rows:
        row["rank"]=ranks_by_arm[row["arm"]]
        row["threshold"]=rules[row["arm"]]["threshold"]
        row["threshold_semantics"]=rules[row["arm"]]["threshold_semantics"]
    days=frame["timestamp"].to_numpy()//86400
    daily=[]
    for day in np.unique(days):
        m=days==day
        for k in rules:
            daily.append(dict(day_utc=datetime.fromtimestamp(int(day)*86400,timezone.utc).date().isoformat(),arm=k,
                              **summarize(y[m],campaigns[m],scores[k][m],flags[k][m])))
    out.mkdir()
    pl.DataFrame(rows).write_csv(out/"comparison.csv")
    pl.DataFrame(daily,infer_schema_length=None).write_csv(out/"daily.csv")
    receipt=dict(study="Security-Gym v4.1 seven-day SSH transfer; no target fitting",url="https://doi.org/10.5281/zenodo.21763493",
        compressed_size=SIZE,compressed_md5=MD5,compressed_sha256=sha(compressed),database_bytes=db_size,database_sha256=db_digest,
        source_protocol_sha256=PROTOCOL_SHA,source_script_sha256=sha(Path(__file__)),adapter_sha256=sha(Path(__import__("scripts.frozen_shadow_models",fromlist=[""]).__file__)),
        controls_sha256={p.name:sha(p) for p in sorted(CONTROLS.iterdir()) if p.is_file()},
        graph_sha256={p.name:sha(p) for p in sorted((TRIAL/"model").iterdir())},rules_sha256=sha(TRIAL/"rules.json"),
        counts=counts,distinct_sources=frame["source_host"].n_unique(),distinct_destinations=frame["destination_host"].n_unique(),
        source_equals_target=int((frame["source_host"]==frame["destination_host"]).sum()),
        timestamp_groups=frame["timestamp"].n_unique(),days_with_eligible_rows=len(np.unique(days)),
        all_authentication_types_out_of_lanl_vocabulary=True,network_logon_in_vocabulary=True,
        limitations="Single normalized VM; composed server background and scripted campaigns, publisher time-window/source labels. No independently adjudicated enterprise incident or lateral path. Raw logs are never exported.",
        files={p.name:sha(p) for p in sorted(out.iterdir())})
    (out/"receipt.json").write_text(json.dumps(receipt,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    return rows


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("compressed",type=Path)
    parser.add_argument("--out",type=Path,default=OUT)
    a=parser.parse_args()
    print(json.dumps(run(a.compressed,a.out),indent=2,allow_nan=False))

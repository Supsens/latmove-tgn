"""Second offline replay, independent tie-group AP and matched flags. No row identifiers exported."""
import argparse
import hashlib
import json
import sqlite3
import tempfile
from pathlib import Path

import numpy as np
import polars as pl
import pyarrow as pa

from .transfer import OUT, eligible
from results_final_delivery.supervised_temporal_shadow.network import sha
from scripts.frozen_shadow_models import TRIAL, score_frame


def tied_ap(y,prob):
    if not y.sum():
        return None
    idx=np.argsort(-prob,kind="stable")
    s,t=prob[idx],y[idx]
    ends=np.r_[np.flatnonzero(s[:-1]!=s[1:])+1,len(s)]
    cumulative=np.cumsum(t)[ends-1]
    gain=np.diff(np.r_[0.,cumulative])/y.sum()
    return float(np.dot(gain,cumulative/ends))


def verify(source,archive=OUT):
    receipt=json.loads((archive/"receipt.json").read_bytes())
    if sha(source)!=receipt["compressed_sha256"]:
        raise ValueError("Unrecognized source")
    if any(sha(archive/k)!=v for k,v in receipt["files"].items()):
        raise ValueError("Changed aggregate")
    with tempfile.TemporaryDirectory(prefix="securitygym-verify-") as tmp:
        path=Path(tmp)/"source.db"
        with pa.input_stream(str(source), compression="zstd") as inp,path.open("xb") as out:
            while block:=inp.read(8*1024*1024):
                if out.tell()+len(block)>receipt["database_bytes"]:
                    raise ValueError("Unexpected database length")
                out.write(block)
        if sha(path)!=receipt["database_sha256"]:
            raise ValueError("Database changed")
        conn=sqlite3.connect(path.as_uri()+"?mode=ro&immutable=1",uri=True)
        try:
            conn.execute("pragma trusted_schema=off")
            f,y,_,counts=eligible(conn)
        finally:
            conn.close()
    if counts!=receipt["counts"]:
        raise ValueError("Cohort changed")
    import torch
    torch.set_num_threads(2)
    scores,flags=score_frame(f)
    rules=json.loads((TRIAL/"rules.json").read_bytes())
    orig=pl.read_csv(archive/"comparison.csv")
    ledger=pl.DataFrame({"label": y}).with_columns([pl.Series(a,scores[a]) for a in sorted(scores)])
    for row in orig.iter_rows(named=True):
        k=row["arm"]
        r=rules[k]
        p=scores[k]
        reconstructed=p>=r["threshold"] if r["threshold_semantics"]=="inclusive" else p>r["threshold"]
        if (not np.array_equal(flags[k],reconstructed) or abs(tied_ap(y,p)-row["average_precision"])>1e-12
            or np.count_nonzero(reconstructed)!=row["alerts"] or np.count_nonzero(reconstructed&(y==1))!=row["matches"]):
            raise ValueError("Repeated score, cutoff or independently calculated AP differ")
    out=archive/"verification"
    out.mkdir(exist_ok=False)
    ledger.write_parquet(out/"label_scores_only.parquet")
    metadata={"study_receipt_sha256":sha(archive/"receipt.json"),"rows":len(y),"models":sorted(scores),
              "second_offline_replay":True,"independent_tie_group_AP_tolerance":1e-12,
              "all_five_flag_vectors_exact":True,"contains_no_event_host_user_time_or_campaign_ids":True,
              "ledger_sha256":sha(out/"label_scores_only.parquet"),"verifier_sha256":sha(Path(__file__))}
    (out/"receipt.json").write_text(json.dumps(metadata,indent=2)+"\n",encoding="utf-8")
    return metadata


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("source",type=Path)
    print(json.dumps(verify(p.parse_args().source),indent=2))

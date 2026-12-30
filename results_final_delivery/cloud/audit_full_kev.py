"""Audit a completed hosted full Kev replay. Refuses all partial measurements. No inference or fitting."""
import argparse
import hashlib
from io import BytesIO
import json
import math
from pathlib import Path
import sys
from zipfile import ZipFile

import numpy as np
import polars as pl

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from scripts.external_auth_scorecard import KEYS, evaluate_scores, sha

COUNT = {"lanl":{"validation":100052,"test":250050}, "external":{"validation":18109,"test":90000}}
HEAD = "3ae667378c2a6230fcf98163ce0354f1ca68665f470c06d5f1b5dc9789cbb327"
BASE = "dc7cdfe2ee4154fa7e30f5b51ca41bfa40174e68"
ADAPTER = "bf75a6a8848ea6960ff2ed108d9ed44c2941174f"
SRC = "6b719c3c3f367295f6ef336f4f751cf5ff970abc"
CHUNK = 4096


def require(ok, message):
    if not ok:
        raise ValueError(str(message))


def read(file):
    return json.loads(file.read_bytes())


def full_gate(completion, study):
    require(completion.get("status") == "complete" and completion.get("rows") == COUNT[study],
            f"Incomplete {study} run; do not compute AP or a threshold from these outputs")


def canonical(study):
    if study == "external":
        data = HERE/"raw/prep/synthetic-auth"
        require(sha(data/"manifest.json") == "831b248179366f3d70ef0e7c79f3de6a0103a0b760e1bd9854d45a6106a3786e","preparer receipt")
        manifest = read(data/"manifest.json")
        result = {}
        for split in COUNT[study]:
            file = data/(split+".parquet")
            require(sha(file) == manifest["parquet_sha256"][file.name],file)
            result[split] = pl.read_parquet(file,columns=KEYS)
        return result
    path = ROOT / "artifacts/portable/flow-20261115-v3/dataset/portable-flow-inputs.bin"
    require(sha(path) == "7ff3e790787144889eb1e8e291fed4ee525e24c04dfc4be9f0fdc7fb84300f08",path)
    with ZipFile(path) as z:
        return {split:pl.read_parquet(BytesIO(z.read("dataset/"+split+".parquet")),columns=KEYS).sort("timestamp","event_id") for split in COUNT[study]}


def audit(study, source, out):
    comp, ident = read(source/"completion.json"), read(source/"execution.json")
    full_gate(comp,study)
    r = read(source/"precision_parity.json")
    training = read(source/"training_parity.json")
    batch = training["chosen_batch"]
    routes = training["candidate_measurements"]
    eligible = [m for m in routes if m["eligible"]]
    require(batch == min(eligible,key=lambda m:m["seconds"])["batch"],"frozen training-only geometry")
    require(routes[0]["batch"] == 1 and routes[0]["canonical_probability_max_abs"] <= .005,"single row parity")
    for m in eligible:
        if m["batch"] != 1:
            require(max(m["head_probability_max_abs"]) <= .025 and min(m["head_spearman"]) >= .98,"batch parity")
    if r["status"] == "passed":
        best = [z for z in r["routes"] if z["dtype"] == r["dtype"] and z["eligible"]]
        require(r["probe_training_rows"] == 96 and len(best) == 1 and max(best[0]["head_probability_max_abs"]) <= .035 and min(best[0]["head_spearman"]) >= .98,"T4 precision")
    else:
        require(r["status"] == "native" and r["dtype"] == "bfloat16","native precision")
    if study == "lanl":
        require((ident["head_sha256"],ident["pinned_base"],ident["pinned_adapter"],ident["pinned_code"]) == (HEAD,BASE,ADAPTER,SRC),"model identity")
        require(ident["precision_check_sha256"] == sha(source/"precision_parity.json") and ident["model_dtype"] == r["dtype"],"bound precision")
        key = {k:v for k,v in ident.items() if k != "precision_check_sha256"}
        key.update(chunk=CHUNK, feature_batch=batch)
    else:
        require((ident["saved_head_sha256"],ident["qwen_base"],ident["kev_release"],ident["kev_source"]) == (HEAD,BASE,ADAPTER,SRC),"model identity")
        require(ident["weight_precision"] == r["dtype"],"bound precision")
        key = {**ident,"batch":batch}
    fingerprint = hashlib.sha256(json.dumps(key,sort_keys=True).encode()).hexdigest()
    require(comp["fingerprint"] == fingerprint,"execution fingerprint")
    canon = canonical(study)
    cols = ["released_score","tuned_score"]
    scores, file_hashes = {}, {}
    for split, keys in canon.items():
        require(keys.height == COUNT[study][split] and keys["event_id"].n_unique() == keys.height,split)
        parts = []
        for offset in range(0, keys.height, CHUNK):
            file = source/split/f"part-{offset:06d}.parquet"
            info, chunk = read(file.with_suffix(".json")), pl.read_parquet(file)
            got = {k:info[k] for k in ("split","offset","fingerprint","batch","count","sha256")}
            expected = {"split":split,"offset":offset,"fingerprint":fingerprint,"batch":batch,"count":min(CHUNK,keys.height-offset),"sha256":sha(file)}
            require(got == expected and chunk.select(KEYS).equals(keys.slice(offset,CHUNK)),file)
            a = chunk.select(cols).to_numpy()
            require(np.isfinite(a).all() and ((a>=0)&(a<=1)).all(),file)
            file_hashes[f"{split}/{file.name}"] = info["sha256"]
            parts.append(chunk)
        scores[split] = pl.concat(parts)
        if study == "external":
            whole = source/(split+"_predictions.parquet")
            require(comp["predictions_sha256"][whole.name] == sha(whole) and scores[split].equals(pl.read_parquet(whole)),whole)
    require(canon["validation"]["timestamp"].max() < canon["test"]["timestamp"].min() and not canon["validation"].join(canon["test"],on="event_id",how="inner").height,"split order")
    rows = []
    for name,col in zip(("kev_released","kev_frozen_lanl"),cols):
        row = evaluate_scores(name,scores["validation"][col].to_numpy(),canon["test"]["label"].to_numpy(),scores["test"][col].to_numpy(),canon["validation"].height//1000)
        reported = comp["test_metrics"][col]
        require(math.isclose(row["test_AP"],reported["average_precision"],abs_tol=1e-12) and
                row["validation_alerts"] == reported["validation_alerts"] and row["tp"] == reported["matched_alerts"] and row["fp"] == reported["unmatched_alerts"] and
                row["threshold"] == reported["threshold"] and (row["threshold_rule"]=="inclusive") == reported["inclusive"], name)
        rows.append(row)
    out.mkdir(parents=True,exist_ok=False)
    pl.DataFrame(rows).write_csv(out/"comparison.csv")
    for name,col in zip(("kev_released","kev_frozen_lanl"),cols):
        dest=out/name; dest.mkdir()
        for split,frame in scores.items():
            frame.select(*KEYS,pl.col(col).alias("anomaly_score")).write_parquet(dest/(split+"_predictions.parquet"))
    proof = {"study":study, "full_coverage":COUNT[study],"fingerprint":fingerprint,"chunk_sha256":file_hashes,
             "provider_completion_sha256":sha(source/"completion.json"),"comparison_sha256":sha(out/"comparison.csv"),"dtype":r["dtype"],"batch":batch}
    (out/"receipt.json").write_text(json.dumps(proof,indent=2)+"\n",encoding="utf-8")
    print(pl.DataFrame(rows))


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--study",choices=COUNT,required=True)
    p.add_argument("--download",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    audit(a.study,a.download,a.out)

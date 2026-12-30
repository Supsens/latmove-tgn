"""LANL-trained logistic transfer control. No target-domain fitting."""

import argparse
import hashlib
import io
import json
import os
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import polars as pl
import sklearn
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

FEATURES = tuple("feature_" + x for x in (
    "pair_count", "source_recency", "destination_recency", "source_fan_out", "destination_fan_in",
    "source_failure_rate", "authentication_type_id", "logon_type_id", "self_loop",
    "current_failure", "pair_recency"))
BUNDLE = "f3877e8500d0d819bd494d4d1360f95eb65115d0d8e7f23fa52a410e8d35ccb0"
KEYS = ["event_id", "timestamp", "label"]


def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def design(frame):
    if not set(FEATURES) <= set(frame.columns):
        raise ValueError("missing frozen feature")
    x = frame.select(FEATURES).to_numpy().astype(np.float64)
    if not np.isfinite(x).all():
        raise ValueError("nonfinite frozen features")
    return x


def run(splits, output):
    if not os.environ.get("KAGGLE_KERNEL_RUN_TYPE"):
        raise RuntimeError("this study requires the hosted Kaggle runner")
    found = list(Path("/kaggle/input").rglob("kev-matched-support.bin"))
    if len(found) != 1 or sha(found[0]) != BUNDLE:
        raise ValueError("unrecognized archived LANL training support")
    if output.exists():
        raise FileExistsError(output)
    with ZipFile(found[0]) as z:
        prefix = "results_tgn_jev_study/kev_label_proxy/"
        data = {}
        for part in ("train", "validation"):
            rows = [json.loads(line) for line in z.read(prefix + part + ".jsonl").splitlines()]
            x = pl.DataFrame([{f:row["state"][f.removeprefix("feature_")] for f in FEATURES}
                              for row in rows])
            ids = [int(r["_meta"]["id"]) for r in rows]
            y = [int(r["questions"]["published_annotation"]["label"]) for r in rows]
            data[part] = (design(x), y, ids)
        expected = pl.read_parquet(io.BytesIO(z.read(prefix + "logistic_validation.parquet")))
    x, y, train_ids = data["train"]
    vx, _, ids = data["validation"]
    if (len(y) != 256 or sum(y) != 128 or ids != expected["event_id"].to_list()
            or len(ids) != 104 or set(ids) & set(train_ids)):
        raise ValueError("unexpected LANL fit/validation identities")
    m = make_pipeline(StandardScaler(), LogisticRegression(random_state=42, max_iter=1000))
    m.fit(x, y)
    delta = float(np.max(np.abs(m.predict_proba(vx)[:,1] - expected["logistic_proxy_score"].to_numpy())))
    if not np.isfinite(delta) or delta > 1e-10:
        raise ValueError(f"LANL coefficient reconstruction was not verified: {delta}")
    manifest = json.loads((splits/"manifest.json").read_bytes())
    if manifest["source"] != "codewithdaniel1/synthetic-enterprise-auth-logs/2" or manifest["feature_columns"] != list(FEATURES):
        raise ValueError("unexpected external normalized input")
    output.mkdir(parents=True)
    files = {}
    for part in ("validation", "test"):
        p = splits/(part+".parquet")
        if sha(p) != manifest["parquet_sha256"][p.name]:
            raise ValueError("split no longer matches manifest")
        f = pl.read_parquet(p, columns=[*KEYS,*FEATURES])
        s = m.predict_proba(design(f))[:,1]
        to = output/(part+"_predictions.parquet")
        f.select(KEYS).with_columns(pl.Series("anomaly_score",s)).write_parquet(to)
        files[to.name] = sha(to)
    evidence = {"model":"logistic_frozen_lanl", "supervision":"256 original balanced LANL rows; no synthetic fitting",
                "dataset_hash":manifest["dataset_hash"], "training_support_sha256":BUNDLE,
                "original_104_validation_probability_max_error":delta, "artifact_sha256":files,
                "scikit_learn":sklearn.__version__, "code_sha256":sha(Path(__file__))}
    (output/"manifest.json").write_text(json.dumps(evidence, indent=2)+"\n",encoding="utf-8")
    print(json.dumps(evidence),flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--splits",required=True,type=Path)
    ap.add_argument("--output",required=True,type=Path)
    a = ap.parse_args()
    run(a.splits,a.output)

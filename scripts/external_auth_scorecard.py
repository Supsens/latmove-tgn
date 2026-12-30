"""Audit already-computed external predictions and build a separate, repeatable scorecard.

From the project root: python -m scripts.external_auth_scorecard --splits path/to/synthetic-auth
--arm logistic VAL_PREDICTIONS TEST_PREDICTIONS [--arm ...] --out NEW_DIRECTORY
"""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import polars as pl
from sklearn.metrics import average_precision_score

from results_tgn_jev_study.xgb_tgn_fixed.run_fixed_fusion import choose_threshold, fixed_fusion

KEYS = ["event_id", "timestamp", "label"]
PRIMARY = ("logistic", "xgboost_supervised", "static_graphsage", "tgn", "fixed_xgb_tgn",
           "kev_released", "kev_frozen_lanl")
PLAN = Path(__file__).resolve().parents[1] / "results_tgn_jev_study/external_public/PROTOCOL.md"


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def aligned(keys, predictions):
    if (keys.height != predictions.height or keys["event_id"].n_unique() != keys.height
            or predictions["event_id"].n_unique() != keys.height):
        raise ValueError("missing, duplicated, or extra predictions")
    joined = keys.join(predictions.select(*KEYS, "anomaly_score"), on=KEYS, how="left",
                       validate="1:1", maintain_order="left")
    scores = joined["anomaly_score"].to_numpy()
    if joined["anomaly_score"].null_count() or not np.isfinite(scores).all():
        raise ValueError("mismatched event keys or missing/nonfinite scores")
    return scores


def evaluate_scores(name, validation, labels, scores, cap):
    threshold, rule, val_count = choose_threshold(validation, cap)
    if len(scores) != len(labels) or set(np.unique(labels)) != {0, 1} or not np.isfinite(scores).all():
        raise ValueError("invalid labeled test predictions")
    flags = scores > threshold if rule == "strict" else scores >= threshold
    truth = labels == 1
    tp, fp = int((flags & truth).sum()), int((flags & ~truth).sum())
    fn = int(truth.sum()) - tp
    return {"model": name, "test_events": len(labels), "test_positives": int(truth.sum()),
            "test_prevalence": float(truth.mean()), "test_AP": float(average_precision_score(labels,scores)),
            "validation_cap": cap, "validation_alerts": val_count, "threshold": threshold,
            "threshold_rule": rule, "test_alerts": int(flags.sum()), "tp": tp, "fp": fp, "fn": fn,
            "precision": tp/(tp+fp) if tp+fp else 0.0, "recall": tp/(tp+fn),
            "f1": 2*tp/(2*tp+fp+fn)}


def run(splits, specs, output):
    paths = [PLAN, splits / "manifest.json", splits / "validation.parquet", splits / "test.parquet"]
    manifest = json.loads(paths[1].read_bytes())
    if (manifest.get("dataset_hash") != "3920cfe0063eb2eca9b98cf961fb4de72fb8acead0b83d74698b3a18934ca7c0"
            or sha(paths[2]) != "92eae08b6d8bb10b48e97a01de7e81039f6c897f4795a7723b8588e127c0355a"
            or sha(paths[3]) != "fea7b88340dd7605fe524139d3deb649137ce8bf43a950f0c3e4bc3f1e81481e"):
        raise ValueError("canonical split bytes differ from the verified Kaggle preparation v1")
    val, test = (pl.read_parquet(p,columns=KEYS) for p in paths[-2:])
    if (test.height != 90000 or val.height < 1000 or val["timestamp"].max() >= test["timestamp"].min()
            or val.join(test, on="event_id",how="inner").height):
        raise ValueError("unexpected study identity, size, chronology or overlap")
    scores = {}
    for name, vp, tp in specs:
        if name in scores or name == "fixed_xgb_tgn":
            raise ValueError("duplicate or reserved arm name")
        vp, tp = Path(vp), Path(tp)
        paths.extend([vp, tp])
        scores[name] = aligned(val, pl.read_parquet(vp)), aligned(test, pl.read_parquet(tp))
    if "xgboost_supervised" in scores and "tgn" in scores:
        xv, xt = scores["xgboost_supervised"]
        gv, gt = scores["tgn"]
        scores["fixed_xgb_tgn"] = fixed_fusion(xv, gv, xv, gv), fixed_fusion(xv, gv, xt, gt)
    rows = [evaluate_scores(name, v, test["label"].to_numpy(), t, val.height//1000)
            for name,(v,t) in scores.items()]
    output.mkdir(parents=True, exist_ok=False)
    pl.DataFrame(rows).write_csv(output/"comparison.csv")
    missing = [name for name in PRIMARY if name not in scores]
    evidence = {"scope": "Independent simulated authentication study; not production generalization",
                "missing_primary_arms": missing, "all_primary_present": not missing,
                "input_file_hashes":[{"file":str(p),"sha256":sha(p)} for p in paths],
                "code_sha256":sha(Path(__file__)), "comparison_sha256":sha(output/"comparison.csv")}
    (output/"receipt.json").write_text(json.dumps(evidence,indent=2)+"\n", encoding="utf-8")
    return evidence


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--splits",type=Path,required=True)
    parser.add_argument("--arm",nargs=3,action="append",required=True,metavar=("NAME","VAL","TEST"))
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    print(json.dumps(run(args.splits,args.arm,args.out),indent=2))

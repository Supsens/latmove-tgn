"""After completed private execution only, audit both Kev heads against baselines on the identical 512 rows."""
import argparse
import json
from pathlib import Path
import re
import sys

import numpy as np
import polars as pl
from sklearn.metrics import average_precision_score

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[2]))
from panel import ID_SHA, TEST_SHA, id_digest, panel_indices
from scripts.external_auth_scorecard import KEYS, fixed_fusion, sha


def checked_scores(keys, pred, col):
    if keys["event_id"].n_unique() != keys.height or not pred.select(KEYS).equals(keys):
        raise ValueError("Nonidentical panel keys, ordering or coverage")
    scores = pred[col].to_numpy()
    if not np.isfinite(scores).all():
        raise ValueError("Nonfinite score")
    return scores


def require(ok, thing):
    if not ok:
        raise ValueError(str(thing))


def relocated_prediction(raw, old_name):
    """Only use the immutable raw/arm suffix, never another machine's absolute prefix."""
    match = re.search(r"(?:^|/)raw/(classical|graph|ablation|attention)/arms/([a-z0-9_]+)/(validation_predictions\.parquet|test_predictions\.parquet)$",
                      str(old_name).replace("\\","/"))
    if not match:
        raise ValueError("Not an accepted raw prediction path")
    stage, arm, name = match.groups()
    return raw / stage / "arms" / arm / name


def run(output, full_scorecard, kev):
    raw = HERE.parent / "raw"
    worker = json.loads((kev / "completion.json").read_bytes())
    full = json.loads((full_scorecard / "receipt.json").read_bytes())
    checks = json.loads((full_scorecard / "cloud_audit.json").read_bytes())
    require(full["comparison_sha256"] == checks["comparison_sha256"] == sha(full_scorecard / "comparison.csv"), "upstream cloud scorecard")
    require(worker["status"] == "complete" and worker["rows"] == 512 and worker["batch"] == 1 and worker["hardware"] == "CPU", "completed frozen geometry")
    require(worker["selection_ids_sha256"] == ID_SHA and worker["test_sha256"] == TEST_SHA, "selection receipt")
    require(worker["protocol_sha256"] == sha(HERE / "PROTOCOL.md") and worker["panel_code_sha256"] == sha(HERE / "panel.py"), "frozen protocol/code")
    require(worker["head_sha256"] == "3ae667378c2a6230fcf98163ce0354f1ca68665f470c06d5f1b5dc9789cbb327", "frozen trained head")
    canon = raw / "prep/synthetic-auth/test.parquet"
    require(sha(canon) == TEST_SHA, canon)
    all_keys = pl.read_parquet(canon, columns=KEYS)
    ix = panel_indices(all_keys.height)
    keys = all_keys[ix]
    require(id_digest(keys["event_id"]) == ID_SHA, "canonical ID digest")
    kp = kev / "predictions.parquet"
    require(sha(kp) == worker["predictions_sha256"], kp)
    pred = pl.read_parquet(kp)
    scores = {"kev_released":checked_scores(keys,pred,"released_score"), "kev_frozen_lanl":checked_scores(keys,pred,"tuned_score")}
    require(all(((x>=0)&(x<=1)).all() for x in scores.values()), "Kev scores outside [0,1]")
    validation = {}
    hashes = {str(kp):sha(kp)}
    for record in full["input_file_hashes"]:
        if not record["file"].endswith("_predictions.parquet"):
            continue
        p = relocated_prediction(raw, record["file"])
        model = p.parent.name
        require(sha(p) == record["sha256"], p)
        hashes[str(p)] = record["sha256"]
        if p.name == "test_predictions.parquet":
            scores[model] = checked_scores(all_keys,pl.read_parquet(p),"anomaly_score")[ix]
        elif model in ("tgn","xgboost_supervised"):
            validation[model] = pl.read_parquet(p,columns=["anomaly_score"])["anomaly_score"].to_numpy()
    x, t = "xgboost_supervised","tgn"
    scores["fixed_xgb_tgn"] = fixed_fusion(validation[x],validation[t],scores[x],scores[t])
    labels = keys["label"].to_numpy()
    rows = [{"model":name,"rows":len(v),"positives":int(labels.sum()),"prevalence":float(labels.mean()),
             "sample_AP":float(average_precision_score(labels,v))} for name,v in scores.items()]
    output.mkdir(parents=True, exist_ok=False)
    pl.DataFrame(rows).write_csv(output/"comparison.csv")
    keys.with_columns(*(pl.Series(name,v) for name,v in scores.items())).write_parquet(output/"matched_panel_predictions.parquet")
    out = {"scope":"Noninterpolated AP on a label-blind uniform sample only; not full public-test AP or an operating point.",
           "panel_id_sha256":ID_SHA, "cloud_completion_sha256":sha(kev/"completion.json"),
           "frozen_protocol_sha256":sha(HERE/"PROTOCOL.md"), "all_scores_sha256":sha(output/"matched_panel_predictions.parquet"),
           "comparison_sha256":sha(output/"comparison.csv"),"source_file_sha256":hashes}
    (output/"receipt.json").write_text(json.dumps(out,indent=2)+"\n",encoding="utf-8")
    print(pl.DataFrame(rows))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--full-scorecard",type=Path,required=True)
    parser.add_argument("--kev",type=Path,required=True)
    args=parser.parse_args()
    run(args.out,args.full_scorecard,args.kev)

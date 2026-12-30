"""Replay the registered external scorecard on verified Kaggle downloads. No model fitting."""
from pathlib import Path
import argparse
import json
import math
import sys

import polars as pl

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.external_auth_scorecard import KEYS, run, sha


def read(p):
    return json.loads(p.read_bytes())


def check(ok, why):
    if not ok:
        raise ValueError(str(why))


def audit(stages, out):
    raw = Path(__file__).resolve().parent / "raw"
    splits = raw / "prep/synthetic-auth"
    pm = splits / "manifest.json"
    prep = read(pm)
    ids = []
    for split, n, pos in (("train",71891,14037),("validation",18109,8523),("test",90000,42300)):
        file = splits / (split + ".parquet")
        check(sha(file) == prep["parquet_sha256"][file.name], file)
        df = pl.read_parquet(file, columns=KEYS)
        check(df.height == n and df["label"].sum() == pos and df["event_id"].n_unique() == n, split)
        check(df["timestamp"].is_sorted(), split + " time order")
        if ids:
            check(ids[-1]["timestamp"].max() < df["timestamp"].min(), split + " boundary")
        ids.append(df)
    check(pl.concat(ids)["event_id"].n_unique() == 180000, "cross-split ID overlap")
    specs, reported, receipts = [], {}, {}
    for stage in stages:
        base = raw / stage
        arms = base / "arms"
        rec = read(base / "kaggle_run_receipt.json")
        completed = read(arms / "stage_complete.json")
        check(rec["stage"] == stage == completed["stage"], stage)
        check(rec["prepared_manifest_sha256"] == sha(pm) and rec["dataset_hash"] == prep["dataset_hash"], stage)
        check(rec["pinned_source_sha256"] == "a9919dfea76cb37b78aff789e18b7f2aeaa351d4a8d7576c9f7d6d939f30d489", stage)
        check(rec["runner_sha256"] == sha(ROOT / "results_tgn_jev_study/external_public/arms/run_external_arms.py"), stage)
        check(rec["stage_complete_sha256"] == sha(arms/"stage_complete.json"), stage)
        check(completed["arms"] == read(arms / "stage.json")["expected_arms"], stage)
        names = list(completed["arms"])
        if stage == "classical":
            check(rec["transfer_exit_code"] == 0, "transfer unsuccessful")
            names += ["logistic_frozen_lanl"]
        for name in names:
            folder = arms / name
            mp = folder / "manifest.json"
            m = read(mp)
            check(m["dataset_hash"] == prep["dataset_hash"], name)
            if name == "logistic_frozen_lanl":
                hashes = m["artifact_sha256"]
                check(m["original_104_validation_probability_max_error"] <= 1e-10, name)
            else:
                c = read(folder / "complete.json")
                check(c["manifest_sha256"] == sha(mp) and c["arm"] == name == m["arm"], name)
                hashes = m["sha256"]
                check(c["sha256"] == hashes, name)
                reported[name] = m
            pair = [folder / (s + "_predictions.parquet") for s in ("validation", "test")]
            for idx, file in enumerate(pair, 1):
                check(sha(file) == hashes[file.name], file)
                check(pl.read_parquet(file, columns=KEYS).equals(ids[idx]), str(file) + " key order")
            specs.append((name, *pair))
        receipts[stage] = {"kernel": rec["kernel"], "version": 1, "receipt_sha256": sha(base / "kaggle_run_receipt.json")}
    evidence = run(splits, specs, out)
    for row in pl.read_csv(out / "comparison.csv").iter_rows(named=True):
        if row["model"] not in reported:
            continue
        m = reported[row["model"]]
        check(math.isclose(m["metrics"]["average_precision"], row["test_AP"], abs_tol=1e-12), row)
        check(all(m["metrics"][k] == row[k] for k in ("tp","fp","fn")), row)
        check(m["validation_rule"]["achieved_alert_count"] == row["validation_alerts"], row)
        check(m["validation_rule"]["threshold_semantics"] == row["threshold_rule"], row)
        check(math.isclose(m["validation_rule"]["threshold"], row["threshold"], rel_tol=1e-14, abs_tol=1e-15), row)
    result = {"stages": receipts, "split_counts": prep["split_counts"], "positive_counts": prep["positive_counts"],
              "checked": "Hashes, strict split chronology, unique and disjoint split IDs, exact ordered prediction IDs/time/labels, recomputed AP, validation cutoff rule and confusion counts.",
              "comparison_sha256": evidence["comparison_sha256"], "missing_primary_arms": evidence["missing_primary_arms"]}
    (out / "cloud_audit.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--stages", nargs="+", required=True, choices=["classical","graph","ablation","attention"])
    p.add_argument("--out", type=Path, required=True, help="New output directory; refuses to replace existing output")
    args = p.parse_args()
    audit(args.stages, args.out)

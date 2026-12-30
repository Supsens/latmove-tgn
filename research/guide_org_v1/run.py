"""Run (or independently re-evaluate) the locked GUIDE incident-triage experiment."""

from __future__ import annotations

import argparse
import gc
import hashlib
import json
import time
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd
import polars as pl

from .evaluate import evaluate
from .features import LABEL, OBS, build, targets
from .models import fit_predict

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CACHE = ROOT / ".build" / "guide-org-v1"
OUT = ROOT / "results_final_delivery" / "guide_org_v1"
PROTOCOL = "aa65cd6c8f0b8bdd6d03f64748012352f19b2a9e53e4ca4644e1bffae6ae458c"
CSV_PREFIX = "589f82c2accf2332b1ceb627bc36d67eb077fe00719beb8eb0ef70812bb5cd65"
ARMS = ("logistic", "static_xgb", "history_xgb", "static_mlp", "temporal_gnn")


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def save_json(path, data):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(data, stream, indent=2, allow_nan=False)
        stream.write("\n")


def now():
    return datetime.now(UTC).isoformat()


def read_grades(source, orgs):
    return (
        pl.scan_parquet(source)
        .filter(pl.col("OrgId").str.strip_chars().is_in(sorted(orgs)))
        .select(LABEL)
        .collect()
    )


def verify_ledger(path, lock):
    if sha(path) != lock["predictions_sha256"]:
        raise ValueError("prediction ledger hash mismatch")


def fresh(folder):
    if folder.exists() and (not folder.is_dir() or any(folder.iterdir())):
        raise FileExistsError(f"Output is not empty: {folder}. Select a fresh directory.")
    folder.mkdir(exist_ok=True, parents=True)


def cohort_row(meta, mask, idx, y, name):
    subset = meta.iloc[idx]
    return dict(
        split=name,
        observed_incidents=len(idx),
        labeled_incidents=int((y >= 0).sum()),
        positives=int((y == 1).sum()),
        observed_orgs=int(subset.org.nunique()),
        labeled_orgs=int(subset.org[y >= 0].nunique()),
        device_history=int(mask[idx, 0].sum()),
        account_history=int(mask[idx, 1].sum()),
        any_history=int(mask[idx].any(axis=1).sum()),
    )


def score_locked(source, work, out):
    lock = json.loads((work / "prediction-lock.json").read_text(encoding="utf-8"))
    ledger = work / "predictions.parquet"
    verify_ledger(ledger, lock)
    if sha(source) != lock["input_sha256"]:
        raise ValueError("input hash mismatch for this prediction ledger")
    frame = pl.read_parquet(ledger).to_pandas()
    y = targets(read_grades(source, set(frame.org)), frame)
    keep = y >= 0
    eligible = frame.loc[keep, ["org", "incident", "decision_time", "lateral"]].copy()
    eligible["y"] = y[keep]
    scores = {arm: frame.loc[keep, arm].to_numpy() for arm in ARMS}
    result = evaluate(eligible, scores, out)
    return result, y


def execute(source, source_info, work, out, *, report=True):
    if sha(HERE / "protocol.md") != PROTOCOL:
        raise ValueError("protocol file changed; check version and newline encoding")
    fresh(out)
    fresh(work)
    start = time.monotonic()
    print("1/4 Building incident observations from nine non-label fields...", flush=True)
    data = pl.read_parquet(source, columns=OBS)
    if len(data) != source_info["row_count"]:
        raise ValueError("source row count mismatch")
    obs = build(data)
    del data
    m = obs.meta
    full = {s: np.flatnonzero(m.split.to_numpy() == s) for s in ("train", "validation", "test")}
    sites = {s: set(m.org.iloc[idx]) for s, idx in full.items()}
    if any(
        sites[a] & sites[b]
        for a, b in (("train", "validation"), ("validation", "test"), ("train", "test"))
    ):
        raise ValueError("organization partitions overlap")
    dev = read_grades(source, sites["train"] | sites["validation"])
    rows = []
    iy = {}
    known = {}
    for s in ("train", "validation"):
        idx = full[s]
        y = targets(dev, m.iloc[idx])
        rows.append(cohort_row(m, obs.mask, idx, y, s))
        iy[s] = idx[y >= 0]
        known[s] = y[y >= 0].astype(np.uint8)
    del dev
    gc.collect()
    print(
        f"2/4 Fitting five arms: {len(iy['train']):,} training, "
        f"{len(iy['validation']):,} validation; "
        f"scoring all {len(full['test']):,} held-out observations...",
        flush=True,
    )
    scores, fit = fit_predict(
        obs.x,
        obs.h,
        obs.mask,
        iy["train"],
        iy["validation"],
        full["test"],
        known["train"],
        known["validation"],
        seed=42,
        out_dir=work / "models",
    )
    if set(scores) != set(ARMS):
        raise ValueError("missing or extra score arms")
    ledger = pl.from_pandas(m.iloc[full["test"]][["org", "incident", "decision_time", "lateral"]])
    for arm in ARMS:
        v = np.asarray(scores[arm])
        if v.shape != (len(ledger),) or not (np.isfinite(v) & (v >= 0) & (v <= 1)).all():
            raise ValueError(f"invalid scores in {arm}")
        ledger = ledger.with_columns(pl.Series(arm, v))
    ledger.write_parquet(work / "predictions.parquet")
    lock = dict(
        predictions_sha256=sha(work / "predictions.parquet"),
        input_sha256=sha(source),
        protocol_sha256=PROTOCOL,
        observations_scored=len(ledger),
        locked_at_utc=now(),
    )
    save_json(work / "prediction-lock.json", lock)
    print(
        "3/4 Held-out predictions locked. Joining test grades and computing paired intervals...",
        flush=True,
    )
    result, y = score_locked(source, work, out)
    rows.append(cohort_row(m, obs.mask, full["test"], y, "test"))
    pd.DataFrame(rows).to_csv(out / "cohort.csv", index=False)
    receipt = dict(
        source=source_info,
        observations=obs.audit,
        fit=fit,
        **lock,
        code_sha256={
            p.name: sha(p)
            for p in (
                HERE / "features.py",
                HERE / "models.py",
                HERE / "evaluate.py",
                HERE / "run.py",
            )
        },
        work_directory=str(work.relative_to(ROOT)) if work.is_relative_to(ROOT) else str(work),
        finished_utc=now(),
        duration_seconds=round(time.monotonic() - start, 1),
    )
    save_json(out / "receipt.json", receipt)
    save_json(out / "evaluation.json", result)
    if report:
        from .reporting import write_report

        write_report(out)
    print(f"4/4 Results: {out}", flush=True)
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--cache", type=Path, default=CACHE, help="contains pinned input.parquet and source.json"
    )
    parser.add_argument("--out", type=Path, default=OUT, help="fresh output directory")
    parser.add_argument("--work", type=Path, help="fresh fit directory (auto-generated by default)")
    parser.add_argument(
        "--reevaluate",
        type=Path,
        help="only rescore existing locked predictions from this fit directory",
    )
    args = parser.parse_args()
    source = args.cache / "input.parquet"
    info = json.loads((args.cache / "source.json").read_text(encoding="utf-8"))
    if (
        info.get("dataset_version") != 2
        or info.get("source_file") != "GUIDE_Train.csv"
        or info.get("row_count") != 1_000_000
        or info.get("csv_prefix_sha256") != CSV_PREFIX
        or sha(source) != info.get("parquet_sha256")
    ):
        parser.error(
            "input does not match the original version-2 one-million-row acquisition receipt"
        )
    if args.reevaluate:
        fresh(args.out)
        result, _ = score_locked(source, args.reevaluate, args.out)
        save_json(args.out / "evaluation.json", result)
        print(f"Recomputed four evaluation tables: {args.out}")
    else:
        work = args.work or args.cache / "fits" / datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
        execute(source, info, work.resolve(), args.out.resolve())


if __name__ == "__main__":
    main()

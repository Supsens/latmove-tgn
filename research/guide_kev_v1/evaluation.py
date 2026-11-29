"""Compare frozen GUIDE follow-up scores against the original locked score ledger."""

import csv
import json
from pathlib import Path

import numpy as np
import pandas as pd
import polars as pl

from research.guide_org_v1 import evaluate as original
from research.guide_org_v1.features import split_for, targets
from research.guide_org_v1.run import ARMS as BASELINE_ARMS
from research.guide_org_v1.run import ROOT, read_grades, save_json, sha

NEW_ARMS = (
    "kev_released",
    "kev_lanl_head",
    "kev_guide_readout",
    "exact_logistic",
    "kev_plus_exact",
)
PRIMARY_CANDIDATES = set(NEW_ARMS) - {"exact_logistic"}
KEY = ["org", "incident"]
META = [*KEY, "decision_time", "lateral"]


def _json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _ledger(path, arms):
    schema = pl.read_parquet_schema(path)
    if set(schema) != {*META, *arms}:
        raise ValueError("ledger schema has extra or missing columns")
    if (
        any(schema[k] != pl.String for k in KEY)
        or not schema["decision_time"].is_integer()
        or schema["lateral"] != pl.Boolean
        or not all(schema[arm].is_numeric() for arm in arms)
    ):
        raise ValueError("ledger contains invalid metadata or score types")
    frame = pl.read_parquet(path, columns=[*META, *arms]).to_pandas()
    if (
        frame.empty
        or frame.isna().any().any()
        or frame.duplicated(KEY).any()
        or any(frame[k].str.strip().eq("").any() for k in KEY)
        or any(split_for(site) != "test" for site in frame.org.unique())
    ):
        raise ValueError("ledger contains empty, duplicate, missing or non-test cases")
    values = frame.loc[:, list(arms)].to_numpy(dtype=np.float64)
    if not (np.isfinite(values) & (values >= 0) & (values <= 1)).all():
        raise ValueError("all observed cases need finite scores in [0, 1]")
    return frame.set_index(KEY)


def _contrasts(meta, scores, primary, comparison):
    pairs = [
        (primary, "logistic"),
        (primary, "exact_logistic"),
        ("kev_guide_readout", "kev_released"),
    ]
    ap = {r["arm"]: r["ap"] for r in comparison}
    y = meta["y"].to_numpy(dtype=np.int64)
    org, names = pd.factorize(meta.org, sort=True)
    n_org = len(names)
    both = 0 < int(y.sum()) < len(y)
    deltas = {p: [] for p in pairs}
    if both:
        ranks = {
            arm: original._RankedAP.prepare(y, scores[arm], org)
            for arm in {a for pair in pairs for a in pair}
        }
        positives = np.bincount(org[y == 1], minlength=n_org)
        counts = np.bincount(org, minlength=n_org)
        rng = np.random.default_rng(original._BOOTSTRAP_SEED)
        for draw in rng.integers(0, n_org, size=(original._BOOTSTRAP_DRAWS, n_org)):
            weights = np.bincount(draw, minlength=n_org)
            pos = int(weights @ positives)
            if 0 < pos < int(weights @ counts):
                sampled = {a: r.weighted_ap(weights, pos) for a, r in ranks.items()}
                for left, right in pairs:
                    deltas[left, right].append(sampled[left] - sampled[right])
    rows = []
    for (left, right), values in deltas.items():
        lo, hi = np.quantile(values, [0.025, 0.975]).tolist() if values else (None, None)
        rows.append(
            dict(
                left=left,
                right=right,
                estimate=ap[left] - ap[right] if both else None,
                ci_lower=lo,
                ci_upper=hi,
                valid_draws=len(values),
                draws=original._BOOTSTRAP_DRAWS,
                organizations=n_org,
                seed=original._BOOTSTRAP_SEED,
            )
        )
    return rows


def evaluate_followup(
    source: Path, baseline_dir: Path, score_path: Path, lock_path: Path, out: Path
) -> dict:
    """Lock and cohort checks precede grade access. Returns only aggregate metrics."""
    output_names = (
        "comparison.csv",
        "per_org.csv",
        "lateral.csv",
        "uncertainty.csv",
        "kev_contrasts.csv",
        "evaluation.json",
    )
    if any((out / name).exists() for name in output_names):
        raise FileExistsError("evaluation outputs already exist; choose a fresh directory")
    lock = _json(lock_path)
    primary = lock.get("primary_arm")
    if primary not in PRIMARY_CANDIDATES:
        raise ValueError("primary arm must be a locked Kev-containing arm")
    receipt = _json(baseline_dir / "receipt.json")
    work = ROOT / receipt["work_directory"]
    baseline_path = work / "predictions.parquet"
    baseline_lock = _json(work / "prediction-lock.json")
    if not (
        sha(source)
        == lock["input_sha256"]
        == receipt["input_sha256"]
        == baseline_lock["input_sha256"]
        and sha(score_path) == lock["predictions_sha256"]
        and sha(baseline_path)
        == lock["baseline_predictions_sha256"]
        == receipt["predictions_sha256"]
        == baseline_lock["predictions_sha256"]
    ):
        raise ValueError("input, follow-up or baseline prediction hash mismatch")

    # Score everyone (including cases without an eligible grade); allow different file order.
    baseline = _ledger(baseline_path, BASELINE_ARMS)
    followup = _ledger(score_path, NEW_ARMS)
    if not (
        len(baseline) == receipt["observations_scored"] == baseline_lock["observations_scored"]
        and len(followup) == len(baseline)
        and baseline.index.isin(followup.index).all()
    ):
        raise ValueError("score ledgers do not cover the exact same observed incident keys")
    followup = followup.reindex(baseline.index)
    for col in ("decision_time", "lateral"):
        if not np.array_equal(baseline[col].to_numpy(), followup[col].to_numpy()):
            raise ValueError(f"score ledgers disagree on {col}")
    all_rows = baseline.join(followup.loc[:, list(NEW_ARMS)], validate="one_to_one").reset_index()

    # First test-grade read; the only eligibility rule is the original unambiguous grade filter.
    y = targets(read_grades(source, set(all_rows.org)), all_rows)
    keep = y >= 0
    meta = all_rows.loc[keep, META].copy()
    meta["y"] = y[keep]
    scores = {
        a: all_rows.loc[keep, a].to_numpy(dtype=np.float64) for a in (*BASELINE_ARMS, *NEW_ARMS)
    }
    result = original.evaluate(meta, scores, out)
    rows = _contrasts(meta, scores, primary, result["comparison"])
    with (out / "kev_contrasts.csv").open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    result.update(
        primary_arm=primary,
        kev_contrasts=rows,
        test_observations=len(all_rows),
        test_ineligible=int((~keep).sum()),
        test_observed_organizations=int(all_rows.org.nunique()),
        input_sha256=lock["input_sha256"],
        predictions_sha256=lock["predictions_sha256"],
        baseline_predictions_sha256=lock["baseline_predictions_sha256"],
    )
    save_json(out / "evaluation.json", result)
    return result

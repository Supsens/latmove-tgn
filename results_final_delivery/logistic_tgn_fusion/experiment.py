"""Run all seven prespecified frozen-score arms; never publishes row-level predictions."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import platform
import warnings
from pathlib import Path

import numpy as np
import polars as pl
import sklearn
from sklearn.exceptions import ConvergenceWarning
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

from latmove_tgn.evaluation.thresholds import apply_alert_threshold, select_threshold_for_alert_budget
from results_final_delivery.external_time_sensitivity import RankedScores

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLAN = ROOT / "docs/superpowers/plans/2026-11-25-logistic-tgn-fusion.md"
PLAN_SHA = "96ed6234d1f178b39506bb2656ed9101ecb3f750717869368e16c02488d1f066"
RAW = ("lr", "tgn", "xgb")
META = {"meta_lr": ("lr",), "meta_lr_tgn": ("lr", "tgn"),
        "meta_lr_xgb": ("lr", "xgb"), "meta_lr_xgb_tgn": ("lr", "xgb", "tgn")}
MATCHED = (("primary_add_tgn_to_lr", "meta_lr_tgn", "meta_lr"),
           ("secondary_add_tgn_to_lr_xgb", "meta_lr_xgb_tgn", "meta_lr_xgb"))
RNG_SEED, DRAWS = 20261124, 500
UNAVAILABLE = "unavailable_fit_prefix_lacks_both_classes"


def validate(frame):
    required = ["event_id", "timestamp", "label", *RAW]
    if not set(required) <= set(frame.columns) or not frame.height:
        raise ValueError("Missing required score/key columns or empty frame")
    if sum(frame.select(required).null_count().row(0)) or frame["event_id"].n_unique() != frame.height:
        raise ValueError("Null score/key or duplicate ID")
    if not frame["timestamp"].dtype.is_integer() or not frame["timestamp"].is_sorted():
        raise ValueError("Expected chronological integer seconds")
    if not frame["label"].is_in([0, 1]).all():
        raise ValueError("Nonbinary label")
    p = frame.select(RAW).to_numpy()
    if not np.isfinite(p).all() or ((p < 0) | (p > 1)).any():
        raise ValueError("Raw scores must be finite probabilities")


def fit_scores(validation, test):
    """Return (suffix, test) predictions per arm; labels enter fitting ONLY on the prefix."""
    validate(validation)
    validate(test)
    times = validation["timestamp"].to_numpy()
    if times[-1] >= test["timestamp"][0] or validation.select("event_id").join(
            test.select("event_id"), on="event_id", how="semi").height:
        raise ValueError("Validation and test overlap in time or identity")
    nominal = 2 * len(times) // 3
    cut = int(np.searchsorted(times, times[nominal], side="left"))
    y = validation["label"].to_numpy()[:cut]
    has_classes = len(np.unique(y)) == 2
    split = dict(validation_events=validation.height, fit_events=cut, fit_positives=int(y.sum()),
                 fit_first_second=int(times[0]) if cut else None,
                 fit_last_second=int(times[cut-1]) if cut else None,
                 suffix_events=len(times)-cut, suffix_first_second=int(times[cut]),
                 suffix_last_second=int(times[-1]), test_first_second=int(test["timestamp"][0]),
                 test_last_second=int(test["timestamp"][-1]), nominal_cut_index=nominal)
    scores = {"raw_"+f: (validation[f].to_numpy()[cut:], test[f].to_numpy()) for f in RAW}
    coefficients = []
    def logits(frame, features):
        probabilities = np.clip(frame.select(features).to_numpy().astype("float64"), 1e-6, 1-1e-6)
        return np.log(probabilities / (1-probabilities))
    for name, features in META.items():
        if not has_classes:
            scores[name] = None
            continue
        v = logits(validation, features)
        scaler = StandardScaler().fit(v[:cut])
        estimator = LogisticRegression(C=1.0, solver="lbfgs", max_iter=1000, fit_intercept=True,
                                       class_weight=None)
        with threadpool_limits(limits=1), warnings.catch_warnings():
            warnings.simplefilter("error", ConvergenceWarning)
            estimator.fit(scaler.transform(v[:cut]), y)
            scores[name] = (estimator.predict_proba(scaler.transform(v[cut:]))[:, 1],
                            estimator.predict_proba(scaler.transform(logits(test, features)))[:, 1])
        for i, feature in enumerate(features):
            coefficients.append(dict(arm=name, feature=feature, prefix_mean_logit=scaler.mean_[i],
                prefix_SD_logit=np.sqrt(scaler.var_[i]), prefix_scale_used=scaler.scale_[i],
                coefficient=estimator.coef_[0, i], intercept=estimator.intercept_[0],
                fit_events=cut, fit_positives=int(y.sum()), iterations=int(estimator.n_iter_[0])))
    return scores, coefficients, split


def evaluate_arm(suffix, scores, labels):
    rule = select_threshold_for_alert_budget(suffix, 1000)
    flags = apply_alert_threshold(scores, rule)
    truth = labels == 1
    tp, fp, fn = int((flags & truth).sum()), int((flags & ~truth).sum()), int((~flags & truth).sum())
    return dict(test_AP=float(average_precision_score(labels, scores)) if truth.any() else None,
                suffix_cap=rule.target_alert_count, suffix_alerts=rule.achieved_alert_count,
                threshold=rule.threshold, threshold_rule=rule.threshold_semantics,
                test_alerts=tp+fp, tp=tp, fp=fp, fn=fn,
                precision=tp/(tp+fp) if tp+fp else 0.0, recall=tp/(tp+fn) if tp+fn else 0.0,
                f1=2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else 0.0)


def paired_contrast(name, left, right, l_scores, r_scores, labels, times):
    days, day_ids = np.unique(times // 86400, return_inverse=True)
    counts = np.bincount(day_ids)
    positives = np.bincount(day_ids, weights=labels).astype(int)
    ranks = [RankedScores(s, labels, day_ids) for s in (l_scores, r_scores)]
    all_days = np.ones(len(days), dtype=int)
    left_ap, right_ap = (r.ap(all_days) for r in ranks)
    daily = []
    for i, day in enumerate(days):
        mask = day_ids == i
        l, r = (float(average_precision_score(labels[mask], s[mask])) if positives[i] else None
                for s in (l_scores, r_scores))
        daily.append(dict(contrast=name, left=left, right=right, day_index=int(day),
            events=int(counts[i]), positives=int(positives[i]), left_AP=l, right_AP=r,
            delta_AP=l-r if l is not None else None,
            status="defined" if l is not None else "undefined_no_positives"))
    values = np.array([d["delta_AP"] for d in daily if d["delta_AP"] is not None])
    rng = np.random.Generator(np.random.PCG64(RNG_SEED))
    deltas = []
    for draw in rng.integers(0, len(days), size=(DRAWS, len(days))):
        multiplicities = np.bincount(draw, minlength=len(days))
        l, r = (rank.ap(multiplicities) for rank in ranks)
        if l is not None:
            deltas.append(l-r)
    lo, hi = np.quantile(deltas, [.025, .975], method="linear") if deltas else (None, None)
    return dict(contrast=name, left=left, right=right, status="defined" if left_ap is not None else "undefined_no_positives",
                left_AP=left_ap, right_AP=right_ap, delta_AP=left_ap-right_ap if left_ap is not None else None,
                days_positive=int((values>0).sum()), days_equal=int((values==0).sum()),
                days_negative=int((values<0).sum()), days_undefined=len(days)-len(values),
                descriptive_p2_5=lo, descriptive_p97_5=hi, defined_draws=len(deltas),
                undefined_draws=DRAWS-len(deltas)), daily


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def run(out: Path):
    if out.exists():
        raise FileExistsError(f"Output already exists: {out}; choose a new directory")
    if sha(PLAN) != PLAN_SHA:
        raise ValueError("Study protocol digest differs")
    from . import loaders
    files = {n: [] for n in ("comparison.csv", "contrasts.csv", "coefficients.csv", "day_contrasts.csv")}
    provenance = {}
    for study in ("lanl", "external"):
        validation, test, identity = loaders.load(study)
        scores, coefficients, split = fit_scores(validation, test)
        labels, times = test["label"].to_numpy(), test["timestamp"].to_numpy()
        context = dict(study=study, **split, test_events=len(labels), test_positives=int(labels.sum()))
        provenance[study] = identity
        summary = {}
        for name, predictions in scores.items():
            metrics = {} if predictions is None else evaluate_arm(*predictions, labels)
            if name.startswith("raw_") and not math.isclose(metrics["test_AP"], identity["archived_test_ap"][name[4:]],
                                                            abs_tol=1e-12, rel_tol=0):
                raise ValueError(f"Raw archived AP does not reproduce: {study}/{name}")
            summary[name] = dict(**context, arm=name, status="available" if predictions is not None else UNAVAILABLE, **metrics)
        for row in summary.values():
            row["delta_AP_vs_raw_xgb"] = (row["test_AP"]-summary["raw_xgb"]["test_AP"]) if "test_AP" in row else None
        files["comparison.csv"].extend(summary.values())
        files["coefficients.csv"].extend(dict(study=study, **r) for r in coefficients)
        for name, left, right in MATCHED:
            if scores[left] is None or scores[right] is None:
                files["contrasts.csv"].append(dict(study=study, contrast=name, left=left, right=right, status=UNAVAILABLE))
                continue
            contrast, daily = paired_contrast(name, left, right, scores[left][1], scores[right][1], labels, times)
            if not math.isclose(contrast["delta_AP"], summary[left]["test_AP"]-summary[right]["test_AP"],
                                abs_tol=1e-12, rel_tol=0):
                raise ValueError("Independent tie-group calculation disagrees with sklearn AP contrast")
            files["contrasts.csv"].append(dict(study=study, **contrast))
            files["day_contrasts.csv"].extend(dict(study=study, **r) for r in daily)
        print(f"{study}: evaluated all seven locked arms on {len(labels):,} held-out rows", flush=True)
    out.mkdir(parents=True, exist_ok=False)
    for name, rows in files.items():
        fields = list(dict.fromkeys(k for row in rows for k in row))
        with (out/name).open("x", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    source_files = (PLAN, Path(__file__), Path(loaders.__file__),
                    ROOT/"src/latmove_tgn/evaluation/thresholds.py", ROOT/"results_final_delivery/external_time_sensitivity.py")
    receipt = dict(schema="locked_logistic_tgn_score_fusion/v1", input_provenance=provenance,
        implementation_sha256={p.relative_to(ROOT).as_posix():sha(p) for p in source_files},
        environment=dict(python=platform.python_version(), sklearn=sklearn.__version__, numpy=np.__version__, polars=pl.__version__),
        model="Natural-proportion prefix-only L2 logistic, C=1, lbfgs, max_iter=1000, intercept; prefix population SD; clipped logit 1e-6; no refit.",
        operating_point="Complete later validation suffix, 1000 alerts/million, tie-safe. Suffix and test labels never enter a fit or threshold.",
        scope="Exploratory same-domain frozen-score fusion, not an independent confirmation or runtime detector.",
        day_analysis=dict(method="Descriptive paired whole-day reweighting; not an inferential confidence interval.",
                          day_index="floor(elapsed seconds / 86400) within each study", draws=DRAWS, rng="PCG64",
                          seed=RNG_SEED, interval="2.5%, 97.5% empirical linear quantiles; omit draws with no positives"),
        output_sha256={name:sha(out/name) for name in files})
    with (out/"receipt.json").open("x", encoding="utf-8", newline="\n") as f:
        json.dump(receipt, f, indent=2, allow_nan=False)
        f.write("\n")
    return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="new directory; never overwrite")
    args = parser.parse_args()
    run(args.out)

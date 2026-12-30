"""Descriptive whole-day reweighting of aligned synthetic authentication predictions."""

import argparse
import csv
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np
import polars as pl
from sklearn.metrics import average_precision_score

from results_final_delivery.rebuild_final_results import (
    DELIVERY, KEYS, ROOT, approx, check_keys, checked, read_json, sha, write_csv, write_json,
)
from scripts import external_auth_scorecard as scorecard

CLOUD = Path("results_final_delivery/cloud")
SPLITS = CLOUD / "raw/prep/synthetic-auth"
GRAPH_SCORECARD = CLOUD / "external_classical_graph_v1"
SOURCE_PIN = "c99ea0fe84846fbf5c4062a40f65962a3fc1964f550a688e74a39a2a71140812"
CONTRASTS = (
    ("tgn", "xgboost_supervised"),
    ("fixed_xgb_tgn", "xgboost_supervised"),
    ("static_graphsage", "tgn"),
)
ARM_PATHS = {
    "xgboost_supervised": CLOUD / "raw/classical/arms/xgboost_supervised",
    "tgn": CLOUD / "raw/graph/arms/tgn",
    "static_graphsage": CLOUD / "raw/graph/arms/static_graphsage",
}
DRAW_COUNT = 500
RNG_SEED = 20261124
FIRST_DAY = 16
DAY_COUNT = 15
SECONDS_PER_DAY = 86400
PLAN = Path("results_final_delivery/EXTERNAL-TIME-SENSITIVITY-PLAN.md")


class RankedScores:
    """Pre-sort descending scores once; each weighted evaluation preserves score ties."""

    def __init__(self, scores, labels, day_ids):
        order = np.argsort(-scores, kind="stable")
        self.days = day_ids[order]
        self.labels = labels[order]
        sorted_scores = scores[order]
        self.starts = np.r_[0, np.flatnonzero(sorted_scores[1:] != sorted_scores[:-1]) + 1]

    def ap(self, counts):
        weights = counts[self.days]
        positives = np.add.reduceat(weights * self.labels, self.starts)
        total = positives.sum()
        if total == 0:
            return None
        cumulative_events = np.cumsum(np.add.reduceat(weights, self.starts))
        cumulative_positives = np.cumsum(positives)
        # Bins with zero new weighted positives contribute nothing; skip them to avoid 0/0.
        contributing = positives > 0
        precision = cumulative_positives[contributing] / cumulative_events[contributing]
        return float(np.sum(precision * positives[contributing]) / total)


def load(inputs):
    receipt = read_json(checked(GRAPH_SCORECARD / "receipt.json", SOURCE_PIN, inputs))
    # The archived receipt contains original machine paths; anchor their safe suffixes locally.
    pinned = {}
    for entry in receipt["input_file_hashes"]:
        origin = Path(str(entry["file"]).replace("\\", "/"))
        if "results_final_delivery" in origin.parts:
            location = origin.parts.index("results_final_delivery")
            pinned[Path(*origin.parts[location:])] = entry["sha256"]
    manifest_path = SPLITS / "manifest.json"
    manifest = read_json(checked(manifest_path, pinned[manifest_path], inputs))
    if (
        manifest["dataset_hash"] != "3920cfe0063eb2eca9b98cf961fb4de72fb8acead0b83d74698b3a18934ca7c0"
        or manifest["split_boundaries"]["origin"] != "2026-05-01T00:00:00"
    ):
        raise ValueError("external cohort or day origin differs from the prepared manifest")
    split_frames = []
    for split, size, positives in (("validation", 18109, 8523), ("test", 90000, 42300)):
        path = SPLITS / f"{split}.parquet"
        frame = pl.read_parquet(checked(path, pinned[path], inputs), columns=KEYS)
        split_frames.append(check_keys(frame, size, positives))
    validation, test = split_frames
    if (
        validation["timestamp"].max() >= test["timestamp"].min()
        or validation.join(test, on="event_id", how="inner").height
    ):
        raise ValueError("external validation/test chronology or disjointness failed")
    scores = {}
    for model, folder in ARM_PATHS.items():
        for split, canonical in (("validation", validation), ("test", test)):
            path = folder / f"{split}_predictions.parquet"
            raw = pl.read_parquet(checked(path, pinned[path], inputs))
            if not raw.select(KEYS).equals(canonical):
                raise ValueError(f"mismatched source order or event keys: {model}/{split}")
            scores[(model, split)] = scorecard.aligned(canonical, raw)
    xgb_val, xgb_test = (scores[("xgboost_supervised", s)] for s in ("validation", "test"))
    tgn_val, tgn_test = (scores[("tgn", s)] for s in ("validation", "test"))
    test_scores = {name: scores[(name, "test")] for name in ARM_PATHS}
    test_scores["fixed_xgb_tgn"] = scorecard.fixed_fusion(xgb_val, tgn_val, xgb_test, tgn_test)
    archive = checked(GRAPH_SCORECARD / "comparison.csv", receipt["comparison_sha256"], inputs)
    with archive.open(encoding="utf-8", newline="") as handle:
        recorded = {row["model"]: float(row["test_AP"]) for row in csv.DictReader(handle)}
    labels = test["label"].to_numpy()
    for model, observed in test_scores.items():
        approx(recorded[model], average_precision_score(labels, observed), model)
    return test, test_scores, manifest, recorded


def analyze(test, scores, manifest, reference):
    labels = test["label"].to_numpy()
    day_index = test["timestamp"].to_numpy() // SECONDS_PER_DAY - (FIRST_DAY - 1)
    if not np.array_equal(np.unique(day_index), np.arange(DAY_COUNT)):
        raise ValueError("no valid fifteen-day coverage; no block-resampling result")
    ranks = {name: RankedScores(values, labels, day_index) for name, values in scores.items()}
    all_days = np.ones(DAY_COUNT, dtype=np.int64)
    observed = {model: rank.ap(all_days) for model, rank in ranks.items()}
    for model, value in observed.items():
        approx(reference[model], value, model)
    daily = []
    origin = date.fromisoformat(manifest["split_boundaries"]["origin"][:10])
    for day in range(DAY_COUNT):
        study_day = day + FIRST_DAY
        event_date = (origin + timedelta(days=study_day - 1)).isoformat()
        mask = day_index == day
        events, positives = int(mask.sum()), int(labels[mask].sum())
        source = manifest["audit"]["per_day"][event_date]
        if (events, positives) != (source["rows"], source["positives"]):
            raise ValueError(f"canonical per-day counts differ from split manifest: {event_date}")
        weights = (np.arange(DAY_COUNT) == day).astype(np.int64)
        row = {
            "study_day": study_day, "calendar_day": event_date, "events": events,
            "positives": positives, "prevalence": positives / events,
            "ap_status": "defined" if positives else "undefined_no_positives",
        }
        daily.append({**row, **{f"{model}_AP": rank.ap(weights) for model, rank in ranks.items()}})
    rng = np.random.Generator(np.random.PCG64(RNG_SEED))
    sampled_days = rng.integers(0, DAY_COUNT, size=(DRAW_COUNT, DAY_COUNT))
    distributions = {name: [] for name in scores}
    draws = []
    for index, sample in enumerate(sampled_days, start=1):
        counts = np.bincount(sample, minlength=DAY_COUNT)
        values = {name: rank.ap(counts) for name, rank in ranks.items()}
        draws.append({
            "draw": index,
            **{f"day_{day}_multiplicity": int(count) for day, count in zip(
                range(FIRST_DAY, FIRST_DAY + DAY_COUNT), counts, strict=True,
            )},
            **{f"{name}_AP": value for name, value in values.items()},
        })
        for name, value in values.items():
            distributions[name].append(np.nan if value is None else value)
    contrasts = []
    for left, right in CONTRASTS:
        delta = np.asarray(distributions[left]) - np.asarray(distributions[right])
        values = delta[np.isfinite(delta)]
        low, high = np.quantile(values, [.025, .975], method="linear") if len(values) else (None, None)
        contrasts.append({
            "left": left, "right": right, "point_difference_AP": observed[left] - observed[right],
            "descriptive_p2_5": low, "descriptive_p97_5": high,
            "proportion_draws_left_higher": float(np.mean(values > 0)) if len(values) else None,
            "valid_draws": len(values), "undefined_draws": len(delta) - len(values),
        })
    return daily, draws, contrasts


def run(target):
    target = target.resolve()
    if not target.is_relative_to(DELIVERY) or target == DELIVERY:
        raise ValueError("choose a new output directory inside results_final_delivery")
    if target.relative_to(DELIVERY).parts[0].casefold() == "cloud":
        raise ValueError("cloud/ is reserved for provider evidence")
    if target.exists():
        raise FileExistsError("destination already exists; choose a new directory")
    inputs = {PLAN.as_posix(): sha(ROOT / PLAN)}
    daily, draws, contrasts = analyze(*load(inputs))
    target.mkdir(parents=True, exist_ok=False)
    files = {
        "daily_average_precision.csv": daily,
        "whole_day_draws.csv": draws,
        "paired_ap_sensitivity.csv": contrasts,
    }
    for name, rows in files.items():
        write_csv(target / name, rows)
    write_json(target / "provenance.json", {
        "scope": "Descriptive whole-day reweighting of one synthetic stream; not a confidence interval.",
        "test_events": 90000, "test_positives": 42300,
        "day_blocks": list(range(FIRST_DAY, FIRST_DAY + DAY_COUNT)),
        "draw_count": DRAW_COUNT, "rng": "NumPy PCG64", "seed": RNG_SEED,
        "scheme": "Paired resample 15 whole day blocks with replacement; use row multiplicities.",
        "input_sha256": dict(sorted(inputs.items())),
        "output_sha256": {name: sha(target / name) for name in files},
        "rebuild_code_sha256": sha(Path(__file__)),
    })
    print(f"External time sensitivity regenerated: {target}")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, help="New directory under results_final_delivery")
    args = cli.parse_args()
    target = args.out or DELIVERY / "rebuilds" / datetime.now().strftime("time-%Y%m%d-%H%M%S-%f")
    try:
        run(target)
    except (OSError, ValueError, KeyError, pl.exceptions.PolarsError) as exc:
        print(f"No external sensitivity result: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

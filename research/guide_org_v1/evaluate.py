"""Matched held-out incident triage; no alert-path or model fitting metrics."""

import csv
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score

_BUDGET = 5
_SHIFT_SECONDS = 8 * 60 * 60
_BOOTSTRAP_DRAWS = 500
_BOOTSTRAP_SEED = 20_261_125
_CONTRASTS = (
    ("temporal_gnn", "history_xgb"),
    ("temporal_gnn", "static_mlp"),
    ("history_xgb", "static_xgb"),
)
_REVIEW_COLUMNS = ("shifts", "incidents", "positives", "reviewed", "hits", "precision", "recall")
_POINT_COLUMNS = (
    "ap",
    "auroc",
    "prevalence",
    "supports_both_classes",
    *_REVIEW_COLUMNS,
    *(f"competitive_{field}" for field in _REVIEW_COLUMNS),
)
_UNCERTAINTY_COLUMNS = (
    "left",
    "right",
    "estimate",
    "ci_lower",
    "ci_upper",
    "valid_draws",
    "draws",
    "organizations",
    "seed",
)

_Row = dict[str, Any]


def _validate(
    meta: pd.DataFrame, scores: dict[str, np.ndarray]
) -> tuple[pd.DataFrame, dict[str, np.ndarray]]:
    required = ["org", "incident", "decision_time", "lateral", "y"]
    if not meta.columns.is_unique or not set(required).issubset(meta):
        raise ValueError(f"metadata must have unique columns and include {required}")
    if meta.empty or not scores:
        raise ValueError("at least one held-out incident and one score arm are required")
    frame = meta.loc[:, required].reset_index(drop=True)
    if frame.isna().any().any():
        raise ValueError("incident metadata must not contain missing values")
    frame = frame.astype({"org": str, "incident": str})
    if frame.duplicated(["org", "incident"]).any():
        raise ValueError("duplicate (org, incident) in held-out metadata")
    if not pd.api.types.is_integer_dtype(frame["decision_time"]):
        raise ValueError("decision_time must contain integer Unix seconds")
    if not pd.api.types.is_bool_dtype(frame["lateral"]):
        raise ValueError("lateral must contain boolean flags")
    if not frame["y"].isin([0, 1]).all():
        raise ValueError("y must contain only 0 or 1")

    aligned = {}
    for arm, values in scores.items():
        if not isinstance(arm, str) or not arm:
            raise ValueError("score arm names must be nonempty strings")
        values = np.asarray(values)
        if values.shape != (len(frame),):
            raise ValueError(f"{arm} scores must be a vector aligned with held-out metadata")
        if (
            values.dtype.kind not in "biuf"
            or not np.isfinite(values).all()
            or not ((values >= 0) & (values <= 1)).all()
        ):
            raise ValueError(f"{arm} scores must be real, finite probabilities in [0, 1]")
        aligned[arm] = values.astype(np.float64, copy=False)
    return frame, aligned


def _incident_digest(org: str, incident: str) -> str:
    key = json.dumps([org, incident], separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def _select(score: np.ndarray, shift: np.ndarray, ties: np.ndarray) -> np.ndarray:
    # Last key in lexsort is the primary key. Score ties never use labels or row order.
    order = np.lexsort((ties, -score, shift))
    sorted_shift = shift[order]
    first = np.r_[True, sorted_shift[1:] != sorted_shift[:-1]]
    position = np.arange(len(order))
    offset = position - np.maximum.accumulate(np.where(first, position, 0))
    selected = np.zeros(len(order), dtype=bool)
    selected[order[offset < _BUDGET]] = True
    return selected


def _ratio(numerator: int, denominator: int) -> float | None:
    return numerator / denominator if denominator else None


def _review(y: np.ndarray, selected: np.ndarray, shift: np.ndarray) -> _Row:
    positives = int(y.sum())
    reviewed = int(selected.sum())
    hits = int(y[selected].sum())
    return {
        "shifts": int(np.unique(shift).size),
        "incidents": len(y),
        "positives": positives,
        "reviewed": reviewed,
        "hits": hits,
        "precision": _ratio(hits, reviewed),
        "recall": _ratio(hits, positives),
    }


def _point(
    y: np.ndarray,
    score: np.ndarray,
    selected: np.ndarray,
    shift: np.ndarray,
    competitive: np.ndarray,
) -> _Row:
    review = _review(y, selected, shift)
    positives = review["positives"]
    both = 0 < positives < len(y)
    competitive_review = _review(y[competitive], selected[competitive], shift[competitive])
    return {
        "ap": float(average_precision_score(y, score)) if positives else None,
        "auroc": float(roc_auc_score(y, score)) if both else None,
        "prevalence": _ratio(positives, len(y)),
        "supports_both_classes": both,
        **review,
        **{f"competitive_{field}": value for field, value in competitive_review.items()},
    }


@dataclass(frozen=True)
class _RankedAP:
    """Care about thresholds with positives only, but include every tied score."""

    ordered_org: np.ndarray
    positive_org: np.ndarray
    positive_starts: np.ndarray
    tied_ends: np.ndarray

    @classmethod
    def prepare(cls, y: np.ndarray, score: np.ndarray, org: np.ndarray) -> "_RankedAP":
        order = np.argsort(-score, kind="stable")
        ordered_score = score[order]
        tied_ends = np.flatnonzero(np.r_[ordered_score[1:] != ordered_score[:-1], True])
        positives = np.flatnonzero(y[order])
        positive_groups = np.searchsorted(tied_ends, positives)
        groups, starts = np.unique(positive_groups, return_index=True)
        return cls(org[order], org[order[positives]], starts, tied_ends[groups])

    def weighted_ap(self, org_weights: np.ndarray, total_positives: int) -> float:
        # One rank pass, no sorting or row replication per draw. All model arms
        # share cluster multiplicities, and every incident in a cluster gets its weight.
        total_at_end = np.cumsum(org_weights[self.ordered_org])[self.tied_ends]
        positive_weights = np.add.reduceat(org_weights[self.positive_org], self.positive_starts)
        cumulative_positives = np.cumsum(positive_weights)
        keep = positive_weights > 0
        precision = cumulative_positives[keep] / total_at_end[keep]
        return float(np.sum(precision * positive_weights[keep]) / total_positives)


def _bootstrap(
    y: np.ndarray,
    scores: dict[str, np.ndarray],
    org: np.ndarray,
    org_count: int,
    pooled_ap: dict[str, float | None],
) -> list[_Row]:
    contrasts = [(left, right) for left, right in _CONTRASTS if left in scores and right in scores]
    if not contrasts:
        return []
    both = 0 < int(y.sum()) < len(y)
    deltas: dict[tuple[str, str], list[float]] = {pair: [] for pair in contrasts}
    if both:
        curves = {
            arm: _RankedAP.prepare(y, scores[arm], org)
            for arm in sorted({arm for pair in contrasts for arm in pair})
        }
        positives_by_org = np.bincount(org[y == 1], minlength=org_count)
        incidents_by_org = np.bincount(org, minlength=org_count)
        rng = np.random.default_rng(_BOOTSTRAP_SEED)
        draws = rng.integers(0, org_count, size=(_BOOTSTRAP_DRAWS, org_count))
        for draw in draws:
            weights = np.bincount(draw, minlength=org_count)
            positives = int(weights @ positives_by_org)
            if positives == 0 or positives == int(weights @ incidents_by_org):
                continue
            sampled_ap = {
                arm: curve.weighted_ap(weights, positives) for arm, curve in curves.items()
            }
            for left, right in contrasts:
                deltas[left, right].append(sampled_ap[left] - sampled_ap[right])

    result = []
    for (left, right), values in deltas.items():
        lower, upper = (
            (float(q) for q in np.quantile(values, [0.025, 0.975]))
            if values
            else (
                None,
                None,
            )
        )
        left_ap, right_ap = pooled_ap[left], pooled_ap[right]
        result.append(
            {
                "left": left,
                "right": right,
                "estimate": left_ap - right_ap
                if both and left_ap is not None and right_ap is not None
                else None,
                "ci_lower": lower,
                "ci_upper": upper,
                "valid_draws": len(values),
                "draws": _BOOTSTRAP_DRAWS,
                "organizations": org_count,
                "seed": _BOOTSTRAP_SEED,
            }
        )
    return result


def _write(directory: Path, table: str, columns: tuple[str, ...], rows: list[_Row]) -> None:
    with (directory / f"{table}.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def evaluate(meta: pd.DataFrame, scores: dict[str, np.ndarray], out_dir: Path) -> dict[str, Any]:
    """Evaluate positional score vectors on a common, held-out incident population.

    Top-five review uses each organization's completed eight-hour UTC queues,
    not an online alert policy. Lateral metrics subset the same selected rows.
    AP is undefined with no positives; AUROC and macro membership need both
    classes. Paired percentile intervals use pooled AP and resample organizations.
    """
    frame, aligned = _validate(meta, scores)
    y = frame["y"].to_numpy(dtype=np.int64)
    lateral = frame["lateral"].to_numpy(dtype=bool)
    org, org_names = pd.factorize(frame["org"], sort=True)
    org_rows = frame.groupby("org", sort=True).indices
    time_block = frame["decision_time"] // _SHIFT_SECONDS
    shift = frame.groupby(["org", time_block], sort=False).ngroup().to_numpy(dtype=np.int64)
    competitive = np.bincount(shift)[shift] > _BUDGET
    ties = np.fromiter(
        (_incident_digest(o, i) for o, i in zip(frame["org"], frame["incident"], strict=True)),
        dtype="S64",
        count=len(frame),
    )
    mixed_org_count = sum(0 < int(y[rows].sum()) < len(rows) for rows in org_rows.values())
    comparison, per_org, lateral_rows = [], [], []
    for arm, score in sorted(aligned.items()):
        selected = _select(score, shift, ties)
        by_org = []
        for name, rows in org_rows.items():
            point = _point(y[rows], score[rows], selected[rows], shift[rows], competitive[rows])
            by_org.append({"arm": arm, "org": name, **point})
        per_org.extend(by_org)
        org_aps = [point["ap"] for point in by_org if point["supports_both_classes"]]
        macro_ap = float(np.mean(org_aps)) if org_aps else None
        comparison.append(
            {
                "arm": arm,
                "macro_ap": macro_ap,
                "macro_ap_organizations": mixed_org_count,
                **_point(y, score, selected, shift, competitive),
            }
        )
        lateral_rows.append(
            {
                "arm": arm,
                **_point(
                    y[lateral],
                    score[lateral],
                    selected[lateral],
                    shift[lateral],
                    competitive[lateral],
                ),
            }
        )
    comparison.sort(key=lambda point: (point["ap"] is None, -(point["ap"] or 0), point["arm"]))
    ranked = [point for point in comparison if point["ap"] is not None]
    leaders = [point["arm"] for point in ranked if point["ap"] == ranked[0]["ap"]]
    uncertainty = _bootstrap(
        y, aligned, org, len(org_names), {point["arm"]: point["ap"] for point in comparison}
    )

    out_dir.mkdir(parents=True, exist_ok=True)
    _write(
        out_dir,
        "comparison",
        ("arm", "macro_ap", "macro_ap_organizations", *_POINT_COLUMNS),
        comparison,
    )
    _write(out_dir, "per_org", ("arm", "org", *_POINT_COLUMNS), per_org)
    _write(out_dir, "lateral", ("arm", *_POINT_COLUMNS), lateral_rows)
    _write(out_dir, "uncertainty", _UNCERTAINTY_COLUMNS, uncertainty)
    positives = int(y.sum())
    return {
        "incidents": len(y),
        "positives": positives,
        "prevalence": _ratio(positives, len(y)),
        "organizations": len(org_names),
        "macro_ap_organizations": mixed_org_count,
        "ranking": [point["arm"] for point in ranked],
        "leaders": leaders,
        "winner": leaders[0] if len(leaders) == 1 else None,
        "comparison": comparison,
        "lateral": lateral_rows,
        "uncertainty": uncertainty,
    }

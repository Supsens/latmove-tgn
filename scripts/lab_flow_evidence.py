"""Read the pinned, hash-audited LANL flow snapshot for the lab dashboard."""

import hashlib
import json
import math
from pathlib import Path
from typing import Any

_INVENTORY_PATH = "docs/phase2/evidence/kaggle-task1-20261124/audited-inventory.json"
# A newer inventory is a new evidence release: review it before updating this pin.
_INVENTORY_SHA256 = "7df6d3ff212a66db0347638bfded9c233919114a266cbed21b8ab23093fe3f4f"
_LABELS = {
    "tgn_attn": "Attention-TGN",
    "gru": "GRU",
    "tgn_gru_mean": "Exact expert mean",
    "star_tgn_hybrid": "Learned hybrid",
    "star_tgn_hybrid_no_risk": "Hybrid, no risk",
    "star_tgn_hybrid_no_path": "Hybrid, no path",
    "star_tgn_hybrid_no_sequence": "Hybrid, no sequence",
    "tgn": "Base TGN",
    "xgboost_supervised": "XGBoost (supervised)",
    "rarity": "Pair rarity",
    "isolation_forest": "Isolation Forest",
}
_SAMPLE_SIZES = {
    "validation_events": 100_052,
    "validation_labeled_positives": 52,
    "test_events": 250_050,
    "test_labeled_positives": 50,
    "test_negative_labeled_events": 250_000,
}
_COVERAGE_KEYS = ("verified_focused", "registered_focused", "verified_core", "registered_core")
_METRICS = ("average_precision", "f1", "precision", "recall")


def _read_verified(root: Path, relative: str, expected_digest: str) -> dict[str, Any]:
    try:
        path = (root / relative).resolve(strict=True)
        path.relative_to(root)
        data = path.read_bytes()
    except (OSError, RuntimeError, ValueError) as exc:
        raise ValueError(f"Focused-flow evidence unavailable: {relative}") from exc
    if hashlib.sha256(data).hexdigest() != expected_digest:
        raise ValueError(f"Focused-flow integrity check failed: {relative}")
    try:
        artifact = json.loads(data)
    except (UnicodeError, ValueError) as exc:
        raise ValueError(f"Focused-flow evidence unavailable: malformed {relative}") from exc
    if not isinstance(artifact, dict):
        raise ValueError(f"Focused-flow evidence unavailable: malformed {relative}")
    return artifact


def _row(run: dict[str, Any]) -> dict[str, Any]:
    run_id = run["run_id"]
    model = run["model"]
    seed = run["seed"]
    if type(seed) is not int or run_id != f"{model}-s{seed}":
        raise ValueError(f"Focused-flow integrity check failed: invalid run ID {run_id}")

    tp, fp, tn, fn = (run[key] for key in ("tp", "fp", "tn", "fn"))
    if (
        any(type(value) is not int or value < 0 for value in (tp, fp, tn, fn))
        or tp + fn != _SAMPLE_SIZES["test_labeled_positives"]
        or fp + tn != _SAMPLE_SIZES["test_negative_labeled_events"]
    ):
        raise ValueError(f"Focused-flow integrity check failed: test counts for {run_id}")

    metrics = {}
    for name in _METRICS:
        value = run[name]
        if type(value) not in (float, int) or not (0 <= value <= 1):
            raise ValueError(f"Focused-flow integrity check failed: invalid {name} for {run_id}")
        metrics[name] = float(value)
    expected = {
        "precision": tp / (tp + fp) if tp + fp else 0.0,
        "recall": tp / (tp + fn),
        "f1": (2 * tp) / (2 * tp + fp + fn),
    }
    if any(not math.isclose(metrics[key], value, abs_tol=1e-12) for key, value in expected.items()):
        raise ValueError(f"Focused-flow integrity check failed: inconsistent metrics for {run_id}")
    return {"id": run_id, "label": _LABELS[model], **metrics, "seed": seed}


def load_flow_evidence(root: Path) -> dict[str, Any]:
    """Return every audited run; raise ValueError rather than return incomplete data."""
    try:
        root = root.resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise ValueError("Focused-flow evidence unavailable: invalid project root") from exc
    inventory = _read_verified(root, _INVENTORY_PATH, _INVENTORY_SHA256)
    if inventory.get("format") != "flow-audited-coverage-v1":
        raise ValueError("Focused-flow evidence unavailable: unsupported inventory format")

    try:
        sources = [_INVENTORY_PATH]
        by_source = {}
        audited = {}
        for key, reference in inventory["sources"].items():
            path = reference["path"]
            report = _read_verified(root, path, reference["sha256"])
            sources.append(path)
            indexed = {}
            for run in report["verified_runs"]:
                row = _row(run)
                run_id = row["id"]
                entry = (run["complete_sha256"], row)
                if run_id in indexed or (run_id in audited and audited[run_id] != entry):
                    raise ValueError(
                        f"Focused-flow integrity check failed: audit conflict for {run_id}"
                    )
                indexed[run_id] = audited[run_id] = entry
            by_source[key] = indexed

        coverage = {key: inventory[key] for key in _COVERAGE_KEYS}
        rows = []
        seen = set()
        for item in inventory["runs"]:
            if item["state"] == "verified":
                run_id = item["run_id"]
                marker, row = by_source[item["source"]][run_id]
                if run_id in seen or marker != item["complete_sha256"]:
                    raise ValueError(f"Focused-flow integrity check failed: inventory row {run_id}")
                seen.add(run_id)
                rows.append(row)
    except (AttributeError, KeyError, TypeError) as exc:
        raise ValueError("Focused-flow evidence unavailable: malformed inventory or audit") from exc

    if seen != audited.keys() or len(rows) != coverage["verified_focused"]:
        raise ValueError("Focused-flow integrity check failed: incomplete verified-run inventory")

    return {
        "rows": rows,
        "sources": sources,
        "sample_sizes": dict(_SAMPLE_SIZES),
        "coverage": coverage,
        "caveats": [
            "Retrospective, enriched LANL flow study; seeds are not independent live deployments.",
            "AP is threshold-free; precision, recall and F1 use the validation-selected target "
            "of 1,000 alerts per million. Actual test alert rates can differ.",
            "Unmatched records are negative-labeled, not confirmed benign.",
            "XGBoost uses supervised training labels; GraphSAGE was not evaluated in this matrix.",
            "This is an incomplete five-seed matrix. It does not establish a flow benefit, "
            "model superiority or independently held-out detection quality.",
        ],
        "validation_alert_target_per_million": 1_000,
    }

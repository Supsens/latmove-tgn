"""Verify the Kev annotation-membership comparison separately from detection."""

import hashlib
import json
import math
from pathlib import Path

import polars as pl
from sklearn.metrics import average_precision_score


def _check(path: Path, digest: str) -> None:
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
            raise ValueError(f"Kev study checksum mismatch: {path.name}")


def load_kev(root: Path) -> dict:
    study = Path("results_tgn_jev_study")
    folder = study / "kev_pointer_rtx3050_seed42"
    proxy = study / "kev_label_proxy"
    metrics = root / folder / "metrics.json"
    _check(metrics, "3892d4b4d69fcc6aa13370331922fa5d401d8ec76611a55623d6dba1b46d7d29")
    saved = json.loads(metrics.read_text(encoding="utf-8"))
    for filename, sha in saved["artifact_sha256"].items():
        _check(root / folder / filename, sha)
    for filename, sha in saved["input_sha256"].items():
        _check(root / proxy / filename, sha)
    frame = pl.read_csv(root / folder / "validation_scores.csv").rename(
        {"published_annotation": "label"}
    )
    logistic = pl.read_parquet(root / proxy / "logistic_validation.parquet")
    keys = ["event_id", "timestamp", "label"]
    if frame.height != 104 or not frame.select(keys).equals(logistic.select(keys)):
        raise ValueError("Kev and logistic validation examples are not paired")
    truth = frame["label"].to_numpy()
    arms = [
        ("released_kev", "Released Kev", frame["released_score"],
         saved["kev_released"]["average_precision"]),
        ("tuned_kev", "Kev with tuned decision head", frame["tuned_head_score"],
         saved["kev_pointer_head_tuned"]["average_precision"]),
        ("logistic", "Logistic regression", logistic["logistic_proxy_score"],
         saved["logistic_reference_unchanged_validation_ap"]),
    ]
    rows = []
    for name, label, scores, expected in arms:
        ap = float(average_precision_score(truth, scores.to_numpy()))
        if not math.isclose(ap, expected, rel_tol=0, abs_tol=1e-12):
            raise ValueError("Recomputed annotation-membership AP differs from the saved receipt")
        rows.append({"id": name, "label": label, "average_precision": ap})
    return {
        "title": "Kev annotation-membership pilot", "rows": rows,
        "sample_sizes": {"train": 256, "validation": 104, "published_positives": 52},
        "caveats": ["Head-only supervision on 256 examples; the pretrained backbone was frozen.",
                    "Balanced retrospective validation (52/104 published positives). "
                    "This endpoint is not attack probability, or comparable to the TGN test."],
        "sources": [(folder / "metrics.json").as_posix(),
                    (folder / "validation_scores.csv").as_posix(),
                    (proxy / "logistic_validation.parquet").as_posix()],
    }

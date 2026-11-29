"""Load checked, saved model results for the local lab; never run an experiment."""

from __future__ import annotations

import csv
import hashlib
import io
import json
from math import isclose
from pathlib import Path
from statistics import mean
from typing import Any

HISTORY = "results_final_matrix/lanl/"
PILOT = "results_tgn_jev_study/robustness_cpu/"
SUMMARY = HISTORY + "lanl_final_summary.csv"
PER_SEED = HISTORY + "lanl_per_seed_all.csv"
AP_BACKUP = HISTORY + "lanl_per_seed_means.csv"
PILOT_SUMMARY = PILOT + "summary.json"
SPLIT_RECEIPT = "artifacts/runs_aws/graphsage-s42-b1000-7a7a427c51/manifest.json"
DATASET_HASH = "f087dcfa1e9a7a61f7378028e04f179186e9d9f574817353578632ace36c2d21"
SEEDS = (42, 43, 44, 45, 46)
BUDGET = 1_000
METRICS = ("average_precision", "f1", "precision", "recall")
MODELS = {
    "rarity": "Pair Rarity",
    "isolation_forest": "Isolation Forest",
    "gru": "GRU",
    "graphsage": "GraphSAGE",
    "tgn": "Base TGN",
    "tgn_no_time": "TGN without time encoding",
    "tgn_no_memory": "TGN without memory",
    "tgn_no_edge_features": "TGN without edge features",
}

# SHA-256 of archived text with LF line endings, independent of checkout conventions.
FILE_DIGESTS = {
    SUMMARY: "2ebafe0782a1a7c887fb4afd38229a40c4a57a188cac631694670a1022af8273",
    PER_SEED: "5b878c41c3911a9da2fc5846845e3b8fea22b34064600426daea02ac94184e7e",
    AP_BACKUP: "fed2688d196a14deecfaad1359c0d9b760663f74c9f3c24902af0c27c2103574",
    PILOT_SUMMARY: "9419be9753dba78c2c01862277bce8ef0582138d8248cc7f14d0d9f749a60d8b",
    SPLIT_RECEIPT: "63d0f516c5f3ba7435c9dc0715cd95c381a39a47f28aa3f00a3cdfd454774c78",
    **{
        f"{PILOT}seed{seed}/receipt.json": digest
        for seed, digest in {
            42: "e2647940fb910efc5dbceda330eea86c0d0be3bd34f5f99ec9b6cee9253c0a28",
            43: "153521c3838d5c088d70a0a751487768950316d7ccc1cf27dbbf8948325ec5fa",
            44: "4f389c83fd388b4f619308f2df79d6cd83cc66e3eaf74bf8346674c5492a2429",
            45: "f35376fcbce6ee19cc220f7dc7729678c0001666eb55f33f912fc183181c5cb2",
            46: "e68296b4239c06ed6b9e5c75b824c2ce6a4dc3fffdcd1663e2da4b28da80481d",
        }.items()
    },
}


class LabEvidenceError(ValueError):
    """A required evidence source is missing, unreadable, or invalid."""


def _checked_text(root: Path, source: str, sources: list[str]) -> str | None:
    try:
        content = (root / source).read_bytes().replace(b"\r\n", b"\n")
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise LabEvidenceError(f"{source}: cannot read archived evidence") from exc
    if hashlib.sha256(content).hexdigest() != FILE_DIGESTS[source]:
        raise LabEvidenceError(f"{source}: checksum mismatch")
    sources.append(source)
    return content.decode("utf-8")


def _csv(text: str) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(text)))


def _agree(left: float, right: float, context: str) -> None:
    if not isclose(left, right, rel_tol=0, abs_tol=1e-12):
        raise LabEvidenceError(f"{context}: saved metrics disagree")


def load_benchmark(root: Path) -> dict[str, Any]:
    """Read the historical five-seed test benchmark, independently of the pilot."""
    sources: list[str] = []
    aggregate = _checked_text(root, SUMMARY, sources)
    detail = _checked_text(root, PER_SEED, sources)
    ranking = detail if detail is not None else _checked_text(root, AP_BACKUP, sources)
    if ranking is None or (aggregate is None and detail is None):
        raise LabEvidenceError(
            f"Historical LANL benchmark evidence is missing: need {PER_SEED}, "
            f"or both {SUMMARY} and {AP_BACKUP}"
        )

    # The AP-only backup contains the same ranking scores at budget 10. AP does not
    # depend on the operating point; threshold-based metrics are never taken from it.
    ranking_budget = BUDGET if detail is not None else 10
    per_seed = {}
    for row in _csv(ranking):
        if int(row["alert_budget_per_million"]) != ranking_budget:
            continue
        key = (row["model_name"], int(row["seed"]))
        if key in per_seed or row["dataset_hash"] != DATASET_HASH:
            raise LabEvidenceError("Historical LANL benchmark has mismatched run identities")
        per_seed[key] = row
    if per_seed.keys() != {(model, seed) for model in MODELS for seed in SEEDS}:
        raise LabEvidenceError("Historical LANL benchmark does not contain every model-seed pair")

    rows = {}
    if aggregate is not None:
        for row in _csv(aggregate):
            if int(row["alert_budget_per_million"]) != BUDGET:
                continue
            model = row["model_name"]
            if model in rows or int(row["seed_count"]) != len(SEEDS):
                raise LabEvidenceError("Historical LANL benchmark has inconsistent seed counts")
            rows[model] = {metric: float(row[metric + "_mean"]) for metric in METRICS}
        if rows.keys() != MODELS.keys():
            raise LabEvidenceError("Historical LANL benchmark summary does not cover every model")

    checked_metrics = METRICS if detail is not None else ("average_precision",)
    for model in MODELS:
        reconstructed = {
            metric: mean(float(per_seed[model, seed][metric]) for seed in SEEDS)
            for metric in checked_metrics
        }
        if aggregate is None:
            rows[model] = reconstructed
        else:
            for metric, derived in reconstructed.items():
                _agree(rows[model][metric], derived, f"Historical {model} {metric}")

    # Verified against a manifest with DATASET_HASH. Those split counts describe
    # the pinned historical matrix, not the live replay or the November protocol.
    sample_sizes = {
        "training_events": 25_000,
        "validation_events": 100_000,
        "test_events": 100_700,
        "test_positives": 700,
    }
    split_text = _checked_text(root, SPLIT_RECEIPT, sources)
    if split_text is not None:
        split = json.loads(split_text)
        if (
            split["dataset_hash"] != DATASET_HASH
            or split["split_event_counts"]
            != {
                "train": sample_sizes["training_events"],
                "validation": sample_sizes["validation_events"],
                "test": sample_sizes["test_events"],
            }
            or split["labelled_event_count"] != sample_sizes["test_positives"]
        ):
            raise LabEvidenceError("Historical LANL benchmark split receipt disagrees")

    paired_ap = [
        {
            "seed": seed,
            **{
                f"{model}_ap": float(per_seed[model, seed]["average_precision"])
                for model in ("tgn", "graphsage", "gru")
            },
        }
        for seed in SEEDS
    ]
    return {
        "title": "Historical five-seed LANL benchmark",
        "description": "Archived authentication-only test results on the same LANL subset.",
        "sources": sources,
        "dataset_hash": DATASET_HASH,
        "caveats": [
            "Chronological, sampled LANL subset; not the full dataset or a live efficacy test.",
            "The five seeds share the same split. Unlabelled events are not verified benign.",
            "F1, precision and recall use a 1,000 alerts/million validation target, not an "
            "equal or guaranteed test alert rate. AP summarizes the full test ranking.",
            "ROC AUC is not reported in the saved historical comparison.",
        ],
        "seeds": list(SEEDS),
        "alert_budget_per_million": BUDGET,
        "sample_sizes": sample_sizes,
        "rows": [
            {"id": model, "label": label, **rows[model], "roc_auc": None}
            for model, label in MODELS.items()
        ],
        "paired_ap": paired_ap,
        "ap_wins_over_graphsage": sum(row["tgn_ap"] > row["graphsage_ap"] for row in paired_ap),
        "paired_seed_count": len(paired_ap),
    }


def _recompute_pilot_ap(
    root: Path,
    receipts: dict[int, dict[str, Any]],
    sample_sizes: dict[str, int],
    arms: dict[str, str],
    sources: list[str],
) -> dict[int, dict[str, float]] | None:
    """Audit the same paired Parquets as audit_tgn_feature_pilot, without weights."""
    train_name = "training_ids.parquet"
    validation_name = "validation_predictions.parquet"
    data = {}
    missing = []
    for seed in SEEDS:
        for name in (train_name, validation_name):
            source = f"{PILOT}seed{seed}/{name}"
            try:
                data[seed, name] = source, (root / source).read_bytes()
            except FileNotFoundError:
                missing.append(source)
            except OSError as exc:
                raise LabEvidenceError(f"{source}: cannot read saved pilot rows") from exc
    if not data:
        return None
    if missing:
        raise LabEvidenceError(f"{', '.join(missing)}: missing from the saved per-event evidence")
    for (seed, name), (source, content) in data.items():
        if seed not in receipts:
            raise LabEvidenceError(f"{source}: missing corresponding CPU pilot receipt")
        if hashlib.sha256(content).hexdigest() != receipts[seed]["artifacts"].get(name):
            raise LabEvidenceError(f"{source}: checksum mismatch")

    # Import these only for a complete, checksummed set of archived row artifacts.
    try:
        import polars as pl
        from sklearn.metrics import average_precision_score
    except ImportError as exc:
        raise LabEvidenceError(
            "Per-event AP verification requires polars and scikit-learn"
        ) from exc

    def read_frame(seed: int, name: str, columns: tuple[str, ...]) -> pl.DataFrame:
        source, content = data[seed, name]
        try:
            frame = pl.read_parquet(io.BytesIO(content), columns=list(columns))
        except (OSError, ValueError, pl.exceptions.PolarsError) as exc:
            raise LabEvidenceError(f"{source}: invalid saved pilot rows") from exc
        if any(frame.null_count().row(0)) or frame["event_id"].n_unique() != frame.height:
            raise LabEvidenceError(f"{source}: null values or duplicate event IDs")
        return frame

    train_keys = ("event_id", "timestamp")
    validation_keys = (*train_keys, "label")
    reference_train = reference_validation = None
    results = {}
    for seed in SEEDS:
        train = read_frame(seed, train_name, train_keys)
        predictions = read_frame(seed, validation_name, (*validation_keys, *arms.values()))
        keys = predictions.select(*validation_keys)
        labels = keys["label"]
        if (
            train.height != sample_sizes["training_events"]
            or keys.height != sample_sizes["validation_events"]
            or not labels.is_in([0, 1]).all()
            or labels.sum() != sample_sizes["validation_positives"]
        ):
            raise LabEvidenceError(f"Corrected-feature seed {seed}: row or label counts differ")
        if reference_train is None:
            reference_train, reference_validation = train, keys
        elif not train.equals(reference_train) or not keys.equals(reference_validation):
            raise LabEvidenceError(
                f"Corrected-feature seed {seed}: ordered validation rows or training IDs differ"
            )
        results[seed] = {}
        for metric, arm in arms.items():
            scores = predictions[arm]
            if not scores.is_finite().all():
                raise LabEvidenceError(f"Corrected-feature seed {seed}: nonfinite scores for {arm}")
            value = float(average_precision_score(labels.to_numpy(), scores.to_numpy()))
            recorded = receipts[seed]["measurements"][arm]["validation_ap"]
            if not isclose(value, recorded, rel_tol=0, abs_tol=1e-12):
                raise LabEvidenceError(
                    f"Corrected-feature seed {seed}: AP does not match for {arm}"
                )
            results[seed][metric] = value
    sources.extend(source for source, _ in data.values())
    return results


def load_corrected_control(root: Path) -> dict[str, Any]:
    """Read the separate validation-only CPU control, independently of the benchmark."""
    sources: list[str] = []
    aggregate = _checked_text(root, PILOT_SUMMARY, sources)
    summary = json.loads(aggregate) if aggregate is not None else None
    sample_sizes = {
        "training_events": 3_000,
        "validation_events": 3_064,
        "validation_positives": 52,
        "epochs": 1,
    }
    arms = {"reused_ap": "reused_positive_features", "recomputed_ap": "recomputed_features"}
    if summary is not None and [row["seed"] for row in summary["runs"]] != list(SEEDS):
        raise LabEvidenceError("Saved corrected-feature summary does not contain every seed")
    rows = []
    receipts = {}
    input_identities = set()
    for index, seed in enumerate(SEEDS):
        source = PILOT + f"seed{seed}/receipt.json"
        text = _checked_text(root, source, sources)
        row = {new: summary["runs"][index][old] for new, old in arms.items()} if summary else {}
        if text is None and not row:
            raise LabEvidenceError(f"Saved corrected-feature evidence is missing: {source}")
        if text is not None:
            receipt = json.loads(text)
            receipts[seed] = receipt
            sizes = {
                "training_events": receipt["training_rows"],
                "validation_events": receipt["validation_rows"],
                "validation_positives": receipt["validation_positive_rows"],
                "epochs": receipt["parameters"]["epochs"],
            }
            if receipt["parameters"]["seed"] != seed or sizes != sample_sizes:
                raise LabEvidenceError(f"{source}: corrected-feature sample differs")
            input_identities.add(
                (
                    receipt["artifacts"]["training_ids.parquet"],
                    receipt["input_hashes"]["validation.parquet"],
                )
            )
            for new, old in arms.items():
                value = receipt["measurements"][old]["validation_ap"]
                if new in row:
                    _agree(row[new], value, source)
                row[new] = value
        delta = row["recomputed_ap"] - row["reused_ap"]
        if summary is not None:
            _agree(delta, summary["runs"][index]["change"], f"Corrected-feature seed {seed}")
        rows.append({"seed": seed, **row, "delta_ap": delta})
    if len(input_identities) > 1:
        raise LabEvidenceError("Corrected-feature receipts disagree on shared input identities")
    recomputed = _recompute_pilot_ap(root, receipts, sample_sizes, arms, sources)
    if recomputed is not None:
        for row in rows:
            row.update(recomputed[row["seed"]])
            row["delta_ap"] = row["recomputed_ap"] - row["reused_ap"]
    means = {key: mean(row[key] for row in rows) for key in (*arms, "delta_ap")}
    if summary is not None:
        for new, old in {**arms, "delta_ap": "change"}.items():
            _agree(means[new], summary["mean"][old], "Corrected-feature mean")

    return {
        "title": "Corrected TGN features vs. reused-feature control",
        "description": "Five-seed CPU pilot: recomputing sampled-link features versus reusing "
        "the observed link's features. These are validation AP results only.",
        "verification_mode": "per_event" if recomputed is not None else "archive_only",
        "verification_note": (
            "AP recalculated from all five seeds' archived prediction rows after checking "
            "artifact hashes, identical ordered validation and training identities, and the "
            "AP in each receipt. No model rerun."
            if recomputed is not None
            else "Per-event artifacts are absent; verified archived summaries or receipts only."
        ),
        "sources": sources,
        "caveats": [
            "All five seeds reused the same retrospective case-control validation set.",
            "One training epoch; no held-out test was accessed. These AP values are "
            "not directly comparable to the historical benchmark or the lab replay.",
        ],
        "sample_sizes": sample_sizes,
        "seeds": rows,
        "means": means,
    }


def load_lab_evidence(root: Path) -> dict[str, Any]:
    """Return JSON-ready historical benchmark and separate validation-only pilot evidence."""
    return {"benchmark": load_benchmark(root), "corrected_control": load_corrected_control(root)}

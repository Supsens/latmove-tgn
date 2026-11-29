"""Build the analyst-edition tables from checked saved results; do not train or score."""

import argparse
import csv
import hashlib
import json
import math
import sys
from pathlib import Path
from statistics import mean

RUN = "tgn-s42-b1000-64ec36fb7d"
RUN_DIGESTS = {
    "event_metrics.json": "4708b721a1edb78ed0f136212ac8dba9d0c342591a7684fe7f03194381ef3dae",
    "manifest.json": "eddfec75951bbd66c8a92fab245fbf0fe739fb42b86bca461cf5d47fc88f6c66",
    "alerts.parquet": "6e15d575fef09893a792c3891018d39583f1bb3c466cdaace506348849f87050",
    "scores.parquet": "c83711f88e4bd45f9c4c8e90f1ee0c33bc34b49f0a658499e873279c73ab5262",
}
FUSION_PROVENANCE_SHA = "03b952e8f6b57827096b995634c58f978a45b345ef84d6e57ae9d36050d3d2e0"
XGB_SUMMARY_SHA = "d50f2d94f5c6cbfcb8651e6af681b719d14f0c3fa534bad294be9ef653c7e76a"
KEV_METRICS_SHA = "3892d4b4d69fcc6aa13370331922fa5d401d8ec76611a55623d6dba1b46d7d29"


def check(path, expected):
    with path.open("rb") as handle:
        actual = hashlib.file_digest(handle, "sha256").hexdigest()
    if actual != expected:
        raise ValueError(f"Evidence hash mismatch: {path}")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def block(command, rows):
    lines = [" & ".join(row) + r" \\" for row in rows]
    return "\\newcommand{\\" + command + "}{%\n" + "\n".join(lines) + "\n}\n"


def fixed(value):
    return f"{float(value):.6f}"


def require(condition, problem):
    if not condition:
        raise ValueError(problem)


def verify_kev_proxy(root):
    import polars as pl
    from sklearn.metrics import average_precision_score

    area = root / "results_tgn_jev_study"
    run = area / "kev_pointer_rtx3050_seed42"
    reference = area / "kev_label_proxy"
    check(run / "metrics.json", KEV_METRICS_SHA)
    receipt = read_json(run / "metrics.json")
    for name, digest in receipt["input_sha256"].items():
        check(reference / name, digest)
    for name, digest in receipt["artifact_sha256"].items():
        check(run / name, digest)

    def keys_from_requests(filename):
        result = []
        with (reference / filename).open(encoding="utf-8") as lines:
            for line in lines:
                request = json.loads(line)
                label = request["questions"]["published_annotation"]["label"]
                require(type(label) is bool, "Kev proxy has a non-boolean label")
                result.append(
                    (int(request["_meta"]["id"]), int(request["_meta"]["group_id"]), int(label))
                )
        return result

    train = keys_from_requests("train.jsonl")
    validation = keys_from_requests("validation.jsonl")
    train_ids = {row[0] for row in train}
    validation_ids = {row[0] for row in validation}
    require(
        len(train) == len(train_ids) == receipt["train_count"] == 256
        and len(validation) == len(validation_ids) == receipt["validation_count"] == 104
        and sum(row[2] for row in validation) == receipt["validation_positives"] == 52
        and train_ids.isdisjoint(validation_ids)
        and max(row[1] for row in train) < min(row[1] for row in validation),
        "Kev proxy training/validation sample changed",
    )
    scores = pl.read_csv(run / "validation_scores.csv")
    logistic = pl.read_parquet(reference / "logistic_validation.parquet")
    require(
        scores.select("event_id", "timestamp", "published_annotation").rows() == validation
        and logistic.select("event_id", "timestamp", "label").rows() == validation,
        "Kev proxy ordered event IDs, timestamps, or labels differ",
    )
    labels = scores["published_annotation"].to_numpy()
    arms = [
        ("Released Kev", scores["released_score"], receipt["kev_released"]["average_precision"]),
        (
            "Kev with tuned pointer head",
            scores["tuned_head_score"],
            receipt["kev_pointer_head_tuned"]["average_precision"],
        ),
        (
            "Logistic reference",
            logistic["logistic_proxy_score"],
            receipt["logistic_reference_unchanged_validation_ap"],
        ),
    ]
    for label, values, saved_ap in arms:
        require(values.is_finite().all(), f"Kev proxy values are not finite: {label}")
        actual = float(average_precision_score(labels, values.to_numpy()))
        require(
            math.isclose(actual, saved_ap, rel_tol=0, abs_tol=1e-12),
            f"Kev average precision disagrees: {label}",
        )
        yield [label, fixed(actual)]


def generate(root):
    sys.path.insert(0, str(root))
    import polars as pl

    from scripts.lab_evidence import load_benchmark

    history = load_benchmark(root)
    require(len(history["rows"]) == 8, "Expected eight historical models")
    require(history["ap_wins_over_graphsage"] == 2, "Historical AP pairing changed")
    yield block(
        "HistoricalModels",
        (
            [
                row["label"],
                *(fixed(row[k]) for k in ("average_precision", "f1", "precision", "recall")),
            ]
            for row in history["rows"]
        ),
    )
    yield block(
        "HistoricalPaired",
        (
            [str(row["seed"]), *(fixed(row[k]) for k in ("tgn_ap", "graphsage_ap", "gru_ap"))]
            for row in history["paired_ap"]
        ),
    )

    fusion = root / "results_tgn_jev_study/mentor_fusion"
    check(fusion / "provenance.json", FUSION_PROVENANCE_SHA)
    for name, digest in read_json(fusion / "provenance.json")["sha256_outputs"].items():
        check(fusion / name, digest)
    with (fusion / "per_seed.csv").open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    summary = read_json(fusion / "summary.json")
    require([int(row["seed"]) for row in rows] == summary["seeds"], "Fusion seeds disagree")
    names = ("corrected_tgn_ap", "pair_rarity_ap", "hybrid_ap", "hybrid_minus_tgn_ap")
    for name in names:
        require(
            math.isclose(mean(float(row[name]) for row in rows), summary["mean"][name]),
            f"Fusion mean disagrees: {name}",
        )
    yield block(
        "RankFusionRows",
        (
            [label, *(fixed(row[name]) for name in names[:3]), f"{float(row[names[3]]):+.6f}"]
            for label, row in [(row["seed"], row) for row in rows] + [("Mean", summary["mean"])]
        ),
    )

    xgb_root = root / "results_tgn_jev_study/xgb_tgn_fixed"
    check(xgb_root / "summary.json", XGB_SUMMARY_SHA)
    xgb = read_json(xgb_root / "summary.json")
    check(xgb_root / "comparison.csv", xgb["provenance"]["comparison_csv_sha256"])
    with (xgb_root / "comparison.csv").open(newline="", encoding="utf-8") as handle:
        xgb_rows = list(csv.DictReader(handle))
    require(
        [row["id"] for row in xgb_rows]
        == ["xgboost_supervised-s42", "tgn-s42", "fixed_xgb_tgn-s42"],
        "XGBoost fusion trial identities changed",
    )
    require(
        xgb["provenance"]["constituent_metrics_verified_against_audit"],
        "XGBoost constituent scores were not verified against the audit",
    )
    yield block(
        "CalibratedFusionRows",
        (
            [
                row["label"],
                *(fixed(row[name]) for name in ("average_precision", "f1", "precision", "recall")),
                row["true_alerts"],
                row["false_alerts"],
            ]
            for row in xgb_rows
        ),
    )

    archive = root / "artifacts/runs" / RUN
    for name, digest in RUN_DIGESTS.items():
        check(archive / name, digest)
    manifest = read_json(archive / "manifest.json")
    metrics = read_json(archive / "event_metrics.json")
    require(
        manifest["run_id"] == RUN and manifest["threshold_semantics"] == "inclusive",
        "Analyst run identity or threshold semantics changed",
    )
    threshold = manifest["threshold"]
    scores = pl.read_parquet(
        archive / "scores.parquet",
        columns=["event_id", "timestamp", "label", "anomaly_score", "is_alert"],
    )
    alerts = pl.read_parquet(archive / "alerts.parquet", columns=["event_id", "timestamp"])
    require(
        scores.height == manifest["event_count"] and scores["event_id"].n_unique() == scores.height,
        "Analyst score archive identity or count changed",
    )
    require(
        ((scores["anomaly_score"] >= threshold) == scores["is_alert"]).all(),
        "Analyst archived flags do not reproduce the threshold",
    )
    keys = ["event_id", "timestamp"]
    require(
        scores.filter(pl.col("is_alert")).select(keys).sort(keys).equals(alerts.sort(keys)),
        "Analyst alert row identities disagree with score decisions",
    )
    counts = [
        scores.filter((pl.col("label") == label) & (pl.col("is_alert") == flag)).height
        for label in (1, 0)
        for flag in (True, False)
    ]
    require(
        counts == [metrics[key] for key in ("tp", "fn", "fp", "tn")],
        "Analyst threshold counts disagree with archived metrics",
    )
    headings = ["Published positive", "No matched annotation", "Total"]
    triples = [
        (*counts[:2], sum(counts[:2])),
        (*counts[2:], sum(counts[2:])),
        (counts[0] + counts[2], counts[1] + counts[3], sum(counts)),
    ]
    yield block(
        "AnalystCounts",
        (
            [label, *(f"{n:,}" for n in cells)]
            for label, cells in zip(headings, triples, strict=True)
        ),
    )
    yield r"\newcommand{\AnalystThreshold}{" + repr(threshold) + "}\n"
    yield block("KevProxyRows", verify_kev_proxy(root))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    content = "% Generated from verified archived study files.\n" + "\n".join(
        generate(args.root.resolve())
    )
    args.output.write_text(content, encoding="ascii", newline="\n")


if __name__ == "__main__":
    main()

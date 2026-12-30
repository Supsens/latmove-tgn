"""Hosted-only audit and descriptive reporting of preserved flow predictions."""

import argparse
import csv
import hashlib
import json
import shutil
import sys
from dataclasses import asdict
from pathlib import Path


def report(controller, source, state, output):
    sys.path.insert(0, str(controller))
    from runtime.portable.artifacts import write_json
    from runtime.portable.session import provider

    provider()
    from cloud.phase2.flow_continue import (
        CONTROLS,
        CORE,
        audit_results,
        audit_selections,
        load_archived_runner,
    )

    runner = load_archived_runner(source)
    import numpy as np
    import polars as pl

    from cloud.phase2.uncertainty import paired_ap_intervals
    from latmove_tgn.evaluation.event_metrics import compute_event_metrics
    from latmove_tgn.evaluation.thresholds import select_threshold_for_alert_budget

    if output.exists():
        raise ValueError("report destination must be new")
    output.mkdir(parents=True)
    results = state / "evidence/results/lanl-flow"
    expected = [f"{model}-s{seed}" for seed in range(42, 47) for model in (*CORE, *CONTROLS)]
    audit = audit_results(results, expected)
    write_json(output / "result-audit.json", audit)
    write_json(output / "selection-audit.json", audit_selections(results, runner.GRID))
    if (state / "evidence/merge-receipt.json").exists():
        shutil.copyfile(state / "evidence/merge-receipt.json", output / "merge-receipt.json")
    rows = {row["run_id"]: row for row in audit["verified_runs"]}
    inventory = [{"run_id": name, "state": "verified" if name in rows else
                  "partial" if (results / "runs" / name).exists() else "pending"}
                 for name in expected]
    write_json(output / "inventory.json", inventory)
    budgets = []
    for run_id in rows:
        run = results / "runs" / run_id
        validation = pl.read_parquet(run / "validation_scores.parquet")
        test = pl.read_parquet(run / "scores.parquet")
        for budget in (100, 1000, 10000):
            rule = select_threshold_for_alert_budget(validation["anomaly_score"].to_numpy(), budget)
            metric = asdict(compute_event_metrics(test["label"].to_numpy(),
                            test["anomaly_score"].to_numpy(), rule, test["timestamp"].to_numpy()))
            budgets.append({"run_id": run_id, "validation_budget_per_million": budget,
                            "validation_events": validation.height,
                            "validation_resolution_per_million": 1e6 / validation.height,
                            "test_events": test.height, "threshold": rule.threshold,
                            "threshold_semantics": rule.threshold_semantics,
                            "test_alerts_per_million": (metric["tp"] + metric["fp"]) * 1e6 / test.height,
                            **{key: value for key, value in metric.items() if not key.startswith("pr_")}})
    if budgets:
        with (output / "operating-points.csv").open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(budgets[0]))
            writer.writeheader()
            writer.writerows(budgets)

    contrasts = []
    for seed in range(42, 47):
        hybrid, mean = (rows.get(f"{name}-s{seed}")
                        for name in ("star_tgn_hybrid", "tgn_gru_mean"))
        if hybrid and mean:
            contrasts.append({"seed": seed, "hybrid_minus_mean_ap":
                              hybrid["average_precision"] - mean["average_precision"]})
    uncertainty = {"state": "pending", "reason": "all five aligned seed pairs are required"}
    if len(contrasts) == 5:
        frames = [[pl.read_parquet(results / "runs" / f"{model}-s{seed}" / "scores.parquet")
                   for seed in range(42, 47)] for model in ("star_tgn_hybrid", "tgn_gru_mean")]
        reference = frames[0][0]
        uncertainty = {"state": "complete", "scope": "exploratory flow hybrid-minus-mean",
                       **paired_ap_intervals(reference["label"].to_numpy(),
                           np.vstack([frame["anomaly_score"].to_numpy() for frame in frames[0]]),
                           np.vstack([frame["anomaly_score"].to_numpy() for frame in frames[1]]),
                           reference["timestamp"].to_numpy(), family_size=1)}
    write_json(output / "hybrid-minus-mean.json", {"per_seed": contrasts, "uncertainty": uncertainty})
    lines = ["# Audited flow results", "", "Descriptive retrospective enriched-LANL evidence.",
             "Thresholds are selected on validation only; test rates can exceed the requested budget.",
             "", f"Verified focused runs: {len(rows)}/55. Core coverage: "
             f"{sum(row['model'] in CORE for row in rows.values())}/35.", "",
             "| Method | Seed | AP | Recall at 1000/M | False alerts | False alerts/M negative-labeled |",
             "|---|---:|---:|---:|---:|---:|"]
    for row in audit["verified_runs"]:
        lines.append(f"| {row['model']} | {row['seed']} | {row['average_precision']:.6f} | "
                     f"{row['recall']:.4f} | {row['fp']} | {row['false_alerts_per_million']:.1f} |")
    lines += ["", "## Hybrid minus identical-expert mean", ""]
    lines.extend(f"- Seed {row['seed']}: AP difference {row['hybrid_minus_mean_ap']:+.6f}."
                 for row in contrasts)
    lines += ["", f"Five-seed uncertainty: {uncertainty['state']}.", "",
              "No production prevalence, calibrated probability, or matched auth-only flow-benefit "
              "claim follows from these results. Missing runs remain in inventory.json."]
    (output / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    labels = {"tgn_attn": "Attention-TGN", "gru": "GRU", "tgn_gru_mean": "Exact expert mean",
              "star_tgn_hybrid": "Learned hybrid", "star_tgn_hybrid_no_risk": "Hybrid: no risk",
              "star_tgn_hybrid_no_path": "Hybrid: no path",
              "star_tgn_hybrid_no_sequence": "Hybrid: no sequence", "tgn": "Base TGN",
              "rarity": "Rarity", "isolation_forest": "Isolation Forest",
              "xgboost_supervised": "XGBoost (supervised)"}
    latex = [r"\begin{table}[t]",
             r"\caption{Audited seed-42 flow comparison. Recall and false alerts use the validation-selected 1{,}000/M threshold.}",
             r"\label{tab:flow-results}", r"\centering\scriptsize",
             r"\begin{tabular}{lrrrr}", r"\toprule",
             r"Model & AP & Recall & FP & FP/M neg. \\", r"\midrule"]
    table_rows = sorted(audit["verified_runs"], key=lambda row: row["model"] == "xgboost_supervised")
    for row in table_rows:
        if row["seed"] != 42:
            continue
        if row["model"] == "xgboost_supervised":
            latex.append(r"\midrule")
        latex.append(f"{labels[row['model']]} & {row['average_precision']:.6f} & "
                     f"{row['recall']:.2f} & {row['fp']} & {row['false_alerts_per_million']:.0f} "
                     + r"\\")
    latex += [r"\bottomrule", r"\end{tabular}", r"\end{table}"]
    (output / "flow-comparison.tex").write_text("\n".join(latex) + "\n", encoding="utf-8")
    write_json(output / "report-manifest.json", {
        "provider": provider(), "report_source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "verified_run_count": len(rows), "expected_run_count": 55,
        "files": {path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                  for path in sorted(output.iterdir()) if path.is_file()},
    })
    print("\n".join(lines), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("controller", "source", "state", "output"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    args = parser.parse_args()
    report(args.controller, args.source, args.state, args.output)

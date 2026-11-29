"""Cloud-only hash/provenance audit and registered canonical ablation analysis."""

import argparse
import csv
import hashlib
import json
import tempfile
from dataclasses import asdict
from pathlib import Path

import numpy as np
import polars as pl
from sklearn.metrics import average_precision_score

from cloud.phase2.identity import ABLATIONS, digest_json, expert_identity, source_identity
from cloud.phase2.run_matrix import verify_complete
from cloud.phase2.uncertainty import paired_ap_intervals
from latmove_tgn.evaluation.event_metrics import compute_event_metrics
from latmove_tgn.evaluation.thresholds import (
    apply_alert_threshold,
    select_threshold_for_alert_budget,
)
from latmove_tgn.models.tgn import TGNScorer
from latmove_tgn.training.cloud_guard import require_cloud

SEEDS = list(range(42, 47))
BUDGETS = (100, 1000, 10000)
REQUIRED = {"manifest.json", "scores.parquet", "validation_scores.parquet",
            "event_metrics.json", "checkpoint/model.pt", "alerts.parquet",
            "paths.json", "path_metrics.json"}


def dump(path, payload):
    path.write_text(json.dumps(payload, indent=2, allow_nan=False), encoding="utf-8")


def check_alignment(reference, frame, columns):
    if (frame["event_id"].n_unique() != frame.height
            or not frame["timestamp"].is_sorted()
            or (reference is not None and not reference.select(columns).equals(
                frame.select(columns)))):
        raise ValueError("paired predictions need identical unique chronological event identities")


def verify_saved_metrics(full_metrics, manifest_metrics, marker_metrics, event_metrics):
    # The runner's event_metrics.json includes PR arrays; its manifest and
    # completion marker intentionally contain scalar metrics only.
    scalar = {k: v for k, v in full_metrics.items() if not k.startswith("pr_")}
    if scalar != manifest_metrics or scalar != marker_metrics:
        raise ValueError("saved primary scalar metrics do not regenerate exactly")
    if json.loads(json.dumps(full_metrics)) != event_metrics:
        raise ValueError("saved event metrics/PR curves do not regenerate exactly")
    return scalar


def render_tex(summaries, paired):
    def name(value):
        return r"\texttt{" + value.replace("_", r"\_") + "}"

    lines = [r"\section{Canonical LANL Ablation Results}\label{sec:canonical-results}",
             "All 20 registered runs completed. The analysis verifies the archived training "
             "source and protocol, artifact hashes, validation-grid choices, checkpoint "
             "mechanism flags and parameter fingerprints. Primary metrics regenerate "
             "exactly from saved predictions. Full optimizer/cache invocation histories "
             "were not durably mirrored, so these checks do not establish total training "
             "cost or an independent optimizer-log audit.",
             r"\begin{table*}[t]\centering\small",
             r"\caption{Canonical authentication ablations: mean over seeds 42--46; "
             r"thresholds selected on validation at 1,000 alerts/million.}",
             r"\label{tab:canonical}\begin{tabular}{lrrrr}\toprule",
             r"Model & Validation AP & Test AP (mean $\pm$ SD) "
             r"& Test recall & Test alerts/million \\",
             r"\midrule"]
    for r in summaries:
        if r["budget_per_million"] == 1000:
            lines.append(f"{name(r['model'])} & {r['validation_ap_mean']:.6f} & "
                f"{r['average_precision_mean']:.6f} $\\pm$ {r['average_precision_sd']:.6f} & "
                f"{r['recall_mean']:.3f} & {r['observed_test_alerts_per_million_mean']:.1f} \\\\")
    lines += [r"\bottomrule\end{tabular}\end{table*}",
              r"\subsection{Paired mechanism contrasts}",
              "Table~\\ref{tab:canonical-paired} reports every prespecified ablation-minus-base "
              "contrast. Shared 86,400-second blocks and shared training seeds are resampled "
              "in 2,000 replicates; score ties and all background events are retained. "
              "Marginal percentile intervals and Bonferroni-adjusted bounds for the "
              "three-comparison family are reported together. Coverage is approximate "
              "under this bootstrap, and one enriched, retrospectively examined LANL "
              "stream does not represent independent organizations.",
              r"\begin{table*}[t]\centering\small",
              r"\caption{Paired AP differences: ablation minus base TGN.}",
              r"\label{tab:canonical-paired}\begin{tabular}{lrrr}\toprule",
              r"Ablation & Mean AP difference & Marginal 95\% CI & Family-wise 95\% bounds \\",
              r"\midrule"]
    for r in paired:
        lines.append(f"{name(r['model_a'])} & {r['mean_ap_difference']:.6f} & "
            f"[{r['ci95'][0]:.6f}, {r['ci95'][1]:.6f}] & "
            f"[{r['familywise_ci95'][0]:.6f}, {r['familywise_ci95'][1]:.6f}] \\\\")
    lines += [r"\bottomrule\end{tabular}\end{table*}",
              r"\subsection{Operating-point sensitivity and interpretation}",
              "The registered 100, 1,000 and 10,000 alerts/million sensitivity is "
              "regenerated separately for every seed. Validation has 100,052 events "
              "and 52 matched positives: attainable rate resolution is approximately "
              "9.995 alerts/million, with target counts 10, 100 and 1,000. Tied "
              "scores can reduce achieved validation counts further. Test has 250,050 "
              "events and 50 matched positives. Thresholds are not refitted on test; "
              "observed test alert rates can differ substantially from the validation "
              "budgets, so ranking AP alone does not establish useful low-budget detection.",
              "The descriptive means and paired uncertainty support component-level "
              "interpretation rather than a universal base-TGN superiority claim. "
              "Removing an input channel can improve ranking under this protocol; "
              "these retrospective contrasts do not by themselves explain the causal "
              "source of a domain shift or select a final serving model. Supervised "
              "XGBoost and historical hybrid comparisons remain separately reported. "
              "Anomaly ranks are not calibrated attack probabilities.",
              r"\noindent\textit{Reproducibility:} canonical source/run-set hashes, "
              "all artifact hashes, per-seed budget metrics and paired intervals are "
              r"in the session-03 \texttt{analysis\_manifest.json}, "
              r"\texttt{audit.json}, \texttt{per\_seed.csv} and \texttt{paired.json}."]
    return "\n".join(lines) + "\n"


def audit_run(run, definition, runset, model_name, seed):
    marker = json.loads((run / "complete.json").read_text())
    if not REQUIRED.issubset(marker["artifact_hashes"]):
        raise ValueError("completion marker omits required artifact hashes")
    verify_complete(run)
    manifest = json.loads((run / "manifest.json").read_text())
    if (manifest["model_name"] != model_name or manifest["seed"] != seed
            or marker["model"] != model_name or marker["seed"] != seed
            or manifest["dataset_hash"] != definition["dataset_hash"]
            or manifest["protocol"]["phase2_runset"] != runset):
        raise ValueError("run identity does not match canonical inventory")
    selection = json.loads((run.parents[1] / f"{model_name}-selection.json").read_text())
    trials = selection["trials"]
    if (selection["selection_split"] != "validation"
            or [trial["configuration"] for trial in trials] != definition["grid"]):
        raise ValueError("selection must cover the registered validation grid")
    chosen = min(trials, key=lambda t: (-t["validation_ap"],
                 t["configuration"]["hidden_dim"], t["configuration"]["learning_rate"]))
    if (chosen["configuration"] != selection["chosen"]
            or manifest["configuration"] != {**selection["chosen"], **ABLATIONS[model_name]}):
        raise ValueError("configuration disagrees with validation-only selection")
    receipt = manifest["protocol"]["training_receipt"]
    expected_identity = expert_identity(definition["source"]["sha256"],
        definition["dataset_hash"], model_name, seed, selection["chosen"], definition["epochs"])
    model = TGNScorer.load(run / "checkpoint/model.pt")
    expected_flags = {"memory": True, "time_encoding": True, "edge_features": True}
    expected_flags.update({{"use_memory": "memory", "use_time_encoding": "time_encoding",
                           "use_edge_features": "edge_features"}[key]: value
                           for key, value in ABLATIONS[model_name].items()})
    if (receipt["expert_identity"] != expected_identity
            or receipt["source_hash"] != definition["source"]["sha256"]
            or receipt["flags"] != expected_flags or model.ablation_flags != expected_flags
            or model.parameter_fingerprint() != receipt["parameter_fingerprint"]):
        raise ValueError("source-bound expert receipt/checkpoint mismatch")
    return manifest, {"run_id": run.name, "complete_sha256": hashlib.sha256(
        (run / "complete.json").read_bytes()).hexdigest(),
        "artifact_hashes": marker["artifact_hashes"], "expert_identity": expected_identity,
        "parameter_fingerprint": receipt["parameter_fingerprint"],
        "invocation": receipt["invocation"], "flags": expected_flags,
        "scope": "source identity/frozen checkpoint verification; not optimizer-log audit"}


def regenerate(runset_dir: Path, output: Path, training_source: Path):
    require_cloud()
    if output.exists():
        raise ValueError("analysis destination must be new")
    definition = json.loads((runset_dir / "runset.json").read_text())
    runset = digest_json(definition)
    if (runset_dir.name != runset or definition["format"] != "phase2-canonical-v1"
            or definition["models"] != ABLATIONS or definition["seeds"] != SEEDS
            or digest_json(definition["source"]["files"]) != definition["source"]["sha256"]):
        raise ValueError("canonical runset definition identity mismatch")
    if source_identity(training_source) != definition["source"]:
        raise ValueError("archived training source differs from recorded runset source")
    if hashlib.sha256((training_source / "docs/phase2/research-protocol.md").read_bytes()
                      ).hexdigest() != definition["protocol_sha256"]:
        raise ValueError("archived registered protocol hash mismatch")
    expected = {f"{name}-s{seed}" for name in ABLATIONS for seed in SEEDS}
    if {p.name for p in (runset_dir / "runs").iterdir() if p.is_dir()} != expected:
        raise ValueError("canonical inventory must contain exactly the registered 20 runs")
    rows, audits, frames = [], [], {}
    test_reference = validation_reference = None
    identity_columns = ["event_id", "timestamp", "source", "destination", "label"]
    for name in ABLATIONS:
        for seed in SEEDS:
            run = runset_dir / "runs" / f"{name}-s{seed}"
            manifest, audit = audit_run(run, definition, runset, name, seed)
            audits.append(audit)
            test = pl.read_parquet(run / "scores.parquet")
            validation = pl.read_parquet(run / "validation_scores.parquet")
            check_alignment(test_reference, test, identity_columns)
            check_alignment(validation_reference, validation, ["event_id", "timestamp", "label"])
            test_reference, validation_reference = test, validation
            counts = manifest["protocol"]["event_counts"]
            positives = manifest["protocol"]["positive_counts"]
            boundaries = manifest["protocol"]["protocol"]
            for partition, frame, lower, upper in (
                    ("validation", validation,
                     boundaries["train_end"], boundaries["validation_end"]),
                    ("test", test, boundaries["validation_end"], boundaries["end_time"])):
                if (frame.height != counts[partition]
                        or frame["label"].sum() != positives[partition]
                        or not frame["label"].is_in([0, 1]).all()
                        or frame["timestamp"].min() < lower or frame["timestamp"].max() >= upper):
                    raise ValueError("prediction partition counts/labels/time boundaries mismatch")
            frames[name, seed] = test["anomaly_score"].to_numpy()
            val_scores = validation["anomaly_score"].to_numpy()
            for budget in BUDGETS:
                rule = select_threshold_for_alert_budget(val_scores, budget)
                full_metrics = asdict(compute_event_metrics(test["label"].to_numpy(),
                    frames[name, seed], rule, test["timestamp"].to_numpy()))
                metrics = {k: v for k, v in full_metrics.items() if not k.startswith("pr_")}
                if budget == 1000:
                    verify_saved_metrics(full_metrics, manifest["metrics"],
                        json.loads((run / "complete.json").read_text())["metrics"],
                        json.loads((run / "event_metrics.json").read_text()))
                    if (rule.threshold != manifest["threshold"]
                            or rule.threshold_semantics != manifest["threshold_semantics"]
                            or not np.array_equal(test["is_alert"].to_numpy(),
                                apply_alert_threshold(frames[name, seed], rule))):
                        raise ValueError("saved primary decision rule mismatch")
                rows.append({"model": name, "seed": seed, "budget_per_million": budget,
                    "validation_ap": float(average_precision_score(
                        validation["label"], val_scores)),
                    "threshold": rule.threshold, "threshold_semantics": rule.threshold_semantics,
                    "validation_event_count": validation.height,
                    "target_validation_alert_count": rule.target_alert_count,
                    "achieved_validation_alert_count": rule.achieved_alert_count,
                    "achieved_validation_alerts_per_million":
                        rule.achieved_validation_alerts_per_million,
                    "validation_rate_resolution_per_million": 1_000_000 / validation.height,
                    "test_event_count": test.height,
                    "observed_test_alerts_per_million":
                        (metrics["tp"] + metrics["fp"]) * 1_000_000 / test.height,
                    **metrics})
    paired = []
    base = np.stack([frames["tgn", seed] for seed in SEEDS])
    for name in list(ABLATIONS)[1:]:
        paired.append({"model_a": name, "model_b": "tgn", **paired_ap_intervals(
            test_reference["label"].to_numpy(), np.stack([frames[name, seed] for seed in SEEDS]),
            base, test_reference["timestamp"].to_numpy())})
    summaries = []
    for name in ABLATIONS:
        for budget in BUDGETS:
            subset = [r for r in rows if r["model"] == name and r["budget_per_million"] == budget]
            summary = {"model": name, "budget_per_million": budget, "seed_count": len(subset)}
            for key in ("average_precision", "validation_ap", "recall", "precision",
                        "false_alerts_per_million", "observed_test_alerts_per_million"):
                values = [r[key] for r in subset]
                summary.update({key + "_mean": float(np.mean(values)),
                                key + "_sd": float(np.std(values, ddof=1))})
            summaries.append(summary)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="canonical-analysis-", dir=output.parent) as temp:
        staged = Path(temp) / "analysis"
        staged.mkdir()
        for filename, values in (("per_seed.csv", rows), ("summary.csv", summaries)):
            with (staged / filename).open("w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=list(values[0]))
                writer.writeheader()
                writer.writerows(values)
        dump(staged / "paired.json", paired)
        dump(staged / "audit.json", audits)
        (staged / "canonical-results.tex").write_text(
            render_tex(summaries, paired), encoding="utf-8")
        lines = ["# Verified canonical LANL ablation results", "",
                 "Five seeds (42-46); validation-selected primary budget 1,000/million.", "",
                 "| Model | Test AP mean ± SD | Recall mean | Test alerts/million mean |",
                 "|---|---:|---:|---:|"]
        for r in summaries:
            if r["budget_per_million"] == 1000:
                lines.append(f"| {r['model']} | {r['average_precision_mean']:.6f} ± "
                    f"{r['average_precision_sd']:.6f} | {r['recall_mean']:.3f} | "
                    f"{r['observed_test_alerts_per_million_mean']:.1f} |")
        lines += ["", "## Paired AP contrasts (ablation minus base)", "",
                  "| Ablation | Mean difference | Marginal 95% CI | Family-wise 95% CI |",
                  "|---|---:|---|---|"]
        for r in paired:
            lines.append(f"| {r['model_a']} | {r['mean_ap_difference']:.6f} | "
                f"[{r['ci95'][0]:.6f}, {r['ci95'][1]:.6f}] | "
                f"[{r['familywise_ci95'][0]:.6f}, {r['familywise_ci95'][1]:.6f}] |")
        lines += ["", "Bonferroni percentile bounds cover the three prespecified contrasts; "
                  "bootstrap coverage is approximate. Day blocks and training seeds are paired; "
                  "this is one retrospectively examined, enriched LANL stream, not independent "
                  "organizations. Test alert rates need not match validation budgets. "
                  "Scores are anomaly ranks, not calibrated attack probabilities."]
        (staged / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
        dump(staged / "analysis_manifest.json", {"format": "phase2-canonical-analysis-v1",
            "runset": runset, "dataset_hash": definition["dataset_hash"], "run_count": len(audits),
            "operating_point_rows": len(rows), "paired_comparisons": len(paired),
            "budgets": BUDGETS, "training_source": definition["source"]["sha256"],
            "analysis_source": source_identity(Path(__file__).resolve().parents[2]),
            "artifact_hashes": {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                                for p in staged.iterdir() if p.is_file()},
            "remaining_provenance": "optimizer/cache history not durably mirrored in session-02; "
                                    "no complete training-cost or independent optimizer-log claim"})
        staged.rename(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runset", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--training-source", type=Path, required=True)
    args = parser.parse_args()
    regenerate(args.runset, args.output, args.training_source)

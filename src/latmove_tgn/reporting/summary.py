"""Evidence-derived result summaries."""

from pathlib import Path


def _number(value: object) -> float:
    if not isinstance(value, (int, float)):
        raise ValueError(f"expected numeric summary value, got {value!r}")
    return float(value)


def build_summary(rows: list[dict[str, object]]) -> dict[str, object]:
    primary_budget = max(_number(row["alert_budget_per_million"]) for row in rows)
    primary_rows = [
        row
        for row in rows
        if _number(row["alert_budget_per_million"]) == primary_budget
    ]
    best_f1 = max(primary_rows, key=lambda row: _number(row["f1_mean"]))
    best_ap = max(primary_rows, key=lambda row: _number(row["average_precision_mean"]))
    best_false = min(primary_rows, key=lambda row: _number(row["false_alerts_mean"]))
    tgn_rows = [row for row in primary_rows if row["model_name"] == "tgn"]
    baseline_rows = [
        row
        for row in primary_rows
        if row["model_name"]
        in {"rarity", "isolation_forest", "gru", "graphsage"}
    ]
    f1_supported_advantage = False
    strongest_baseline: dict[str, object] | None = None
    ap_margin: float | None = None
    ap_leader = False
    ap_separated = False
    tgn_ap: float | None = None
    if tgn_rows and baseline_rows:
        tgn = tgn_rows[0]
        strongest_baseline = max(
            baseline_rows,
            key=lambda row: _number(row["average_precision_mean"]),
        )
        tgn_ap = _number(tgn["average_precision_mean"])
        baseline_ap = _number(strongest_baseline["average_precision_mean"])
        ap_margin = tgn_ap - baseline_ap
        ap_leader = ap_margin > 0.0
        ap_separated = _number(tgn["average_precision_ci_low"]) > _number(
            strongest_baseline["average_precision_ci_high"]
        )
        f1_supported_advantage = _number(tgn["f1_ci_low"]) > max(
            _number(row["f1_ci_high"]) for row in baseline_rows
        )
    return {
        "best_f1_model": best_f1["model_name"],
        "best_f1_mean": best_f1["f1_mean"],
        "best_average_precision_model": best_ap["model_name"],
        "best_average_precision_mean": best_ap["average_precision_mean"],
        "lowest_false_alert_model": best_false["model_name"],
        "lowest_false_alerts_per_million": best_false["false_alerts_mean"],
        "comparison_alert_budget_per_million": int(primary_budget),
        "strongest_baseline_average_precision_model": (
            strongest_baseline["model_name"] if strongest_baseline else None
        ),
        "strongest_baseline_average_precision_mean": (
            strongest_baseline["average_precision_mean"]
            if strongest_baseline
            else None
        ),
        "tgn_average_precision_mean": tgn_ap,
        "tgn_average_precision_minus_best_baseline": ap_margin,
        "tgn_average_precision_leader": ap_leader,
        "tgn_average_precision_ci_separated": ap_separated,
        "tgn_f1_advantage_statistically_separated": f1_supported_advantage,
    }


def write_summary(rows: list[dict[str, object]], output_dir: Path) -> dict[str, object]:
    summary = build_summary(rows)
    advantage = (
        "The TGN F1 confidence interval is separated above all configured baselines."
        if summary["tgn_f1_advantage_statistically_separated"]
        else "The generated runs do not establish a confidence-separated TGN F1 advantage."
    )
    best_f1 = _number(summary["best_f1_mean"])
    best_average_precision = _number(summary["best_average_precision_mean"])
    lowest_false_alerts = _number(summary["lowest_false_alerts_per_million"])
    tgn_ap = summary["tgn_average_precision_mean"]
    baseline_ap = summary["strongest_baseline_average_precision_mean"]
    ap_margin = summary["tgn_average_precision_minus_best_baseline"]
    if all(isinstance(value, (int, float)) for value in (tgn_ap, baseline_ap, ap_margin)):
        tgn_ap_number = _number(tgn_ap)
        baseline_ap_number = _number(baseline_ap)
        ap_margin_number = _number(ap_margin)
        comparison = (
            f"- TGN mean AP: {tgn_ap_number:.4f}; strongest primary baseline "
            f"({summary['strongest_baseline_average_precision_model']}): "
            f"{baseline_ap_number:.4f}; difference: {ap_margin_number:+.4f}.\n"
            f"- TGN AP confidence interval separated above that baseline: "
            f"{str(summary['tgn_average_precision_ci_separated']).lower()}."
        )
    else:
        comparison = "- A TGN-versus-baseline AP comparison was unavailable."
    markdown = f"""# Generated findings

- Best mean F1: {summary['best_f1_model']} ({best_f1:.4f}).
- Best mean average precision: {summary['best_average_precision_model']} \
({best_average_precision:.4f}).
- Lowest false alerts per million label-0 (unlabelled) test events: \
{summary['lowest_false_alert_model']} ({lowest_false_alerts:.2f}).
- Comparison target: {summary['comparison_alert_budget_per_million']} validation alerts per million.
{comparison}
- {advantage}

These statements are generated from immutable run artifacts. They are not manually
edited to favour a model. Label-0 is the false-alert denominator and does not mean
confirmed benign. LANL has no complete path truth; reconstructed alert sequences
are exploratory and unvalidated.
"""
    (output_dir / "summary.md").write_text(markdown, encoding="utf-8")
    return summary

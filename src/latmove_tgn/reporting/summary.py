"""Evidence-derived result summaries."""

from pathlib import Path


def _number(value: object) -> float:
    if not isinstance(value, (int, float)):
        raise ValueError(f"expected numeric summary value, got {value!r}")
    return float(value)


def build_summary(rows: list[dict[str, object]]) -> dict[str, object]:
    best_f1 = max(rows, key=lambda row: _number(row["f1_mean"]))
    best_ap = max(rows, key=lambda row: _number(row["average_precision_mean"]))
    best_false = min(rows, key=lambda row: _number(row["false_alerts_mean"]))
    tgn_rows = [row for row in rows if row["model_name"] == "tgn"]
    baseline_rows = [
        row
        for row in rows
        if row["model_name"]
        in {"rarity", "isolation_forest", "gru", "graphsage"}
    ]
    supported_advantage = False
    if tgn_rows and baseline_rows:
        tgn = tgn_rows[0]
        supported_advantage = _number(tgn["f1_ci_low"]) > max(
            _number(row["f1_ci_high"]) for row in baseline_rows
        )
    return {
        "best_f1_model": best_f1["model_name"],
        "best_f1_mean": best_f1["f1_mean"],
        "best_average_precision_model": best_ap["model_name"],
        "best_average_precision_mean": best_ap["average_precision_mean"],
        "lowest_false_alert_model": best_false["model_name"],
        "lowest_false_alerts_per_million": best_false["false_alerts_mean"],
        "tgn_f1_advantage_statistically_separated": supported_advantage,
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
    markdown = f"""# Generated findings

- Best mean F1: {summary['best_f1_model']} ({best_f1:.4f}).
- Best mean average precision: {summary['best_average_precision_model']} \
({best_average_precision:.4f}).
- Lowest false alerts per million benign events: \
{summary['lowest_false_alert_model']} ({lowest_false_alerts:.2f}).
- {advantage}

These statements are generated from immutable run artifacts. They are not manually
edited to favour a model.
"""
    (output_dir / "summary.md").write_text(markdown, encoding="utf-8")
    return summary

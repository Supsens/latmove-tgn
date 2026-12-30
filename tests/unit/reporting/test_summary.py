import pytest

from latmove_tgn.reporting.summary import build_summary


def row(
    model: str,
    average_precision: float,
    ap_low: float,
    ap_high: float,
) -> dict[str, object]:
    return {
        "model_name": model,
        "alert_budget_per_million": 1000,
        "f1_mean": average_precision,
        "f1_ci_low": ap_low,
        "f1_ci_high": ap_high,
        "average_precision_mean": average_precision,
        "average_precision_ci_low": ap_low,
        "average_precision_ci_high": ap_high,
        "false_alerts_mean": 100.0,
    }


def test_summary_quantifies_tgn_against_strongest_primary_baseline() -> None:
    summary = build_summary(
        [
            row("rarity", 0.60, 0.55, 0.65),
            row("graphsage", 0.70, 0.65, 0.75),
            row("tgn", 0.80, 0.78, 0.82),
            row("tgn_no_time", 0.90, 0.88, 0.92),
        ]
    )

    assert summary["strongest_baseline_average_precision_model"] == "graphsage"
    assert summary["tgn_average_precision_minus_best_baseline"] == pytest.approx(0.1)
    assert summary["tgn_average_precision_leader"] is True
    assert summary["tgn_average_precision_ci_separated"] is True


def test_all_summary_leaders_are_selected_from_primary_budget_only() -> None:
    low_budget_outlier = row("rarity", 0.99, 0.98, 1.0)
    low_budget_outlier["alert_budget_per_million"] = 10
    low_budget_outlier["false_alerts_mean"] = 0.0
    primary_rarity = row("rarity", 0.60, 0.55, 0.65)
    primary_rarity["false_alerts_mean"] = 50.0
    primary_tgn = row("tgn", 0.80, 0.75, 0.85)
    primary_tgn["false_alerts_mean"] = 100.0

    summary = build_summary([low_budget_outlier, primary_rarity, primary_tgn])

    assert summary["comparison_alert_budget_per_million"] == 1000
    assert summary["best_f1_model"] == "tgn"
    assert summary["best_average_precision_model"] == "tgn"
    assert summary["lowest_false_alert_model"] == "rarity"

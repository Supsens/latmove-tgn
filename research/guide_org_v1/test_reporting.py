import csv
import json

import numpy as np
import pandas as pd
import pytest

from research.guide_org_v1.evaluate import evaluate


def _result(directory, *, tied=False, all_negative=False, mismatched=False):
    from research.guide_org_v1.reporting import write_report

    labels = [1, 0, 0, 0, 0, 1, 1, 0, 1, 0]
    visits = pd.DataFrame(
        {
            "org": ["A"] * 6 + ["B"] * 2 + ["C"] * 2,
            "incident": range(10),
            "decision_time": list(range(10)),
            "lateral": [False, True, False, False, False, True, True, False, True, False],
            "y": [0] * 10 if all_negative else labels,
        }
    )
    graph = np.array([0.9, 0.6, 0.5, 0.4, 0.3, 0.1, 0.8, 0.2, 0.7, 0])
    history = np.array([0.65, 0.95, 0.9, 0.85, 0.1, 0.6, 0.3, 0.99, 0.2, 1])
    evaluate(
        visits,
        {"temporal_gnn": graph, "history_xgb": graph if tied else history},
        directory,
    )
    with (directory / "cohort.csv").open("w", newline="", encoding="utf-8") as stream:
        csv.writer(stream).writerows(
            [
                [
                    "split",
                    "observed_incidents",
                    "labeled_incidents",
                    "positives",
                    "observed_orgs",
                    "labeled_orgs",
                    "device_history",
                    "account_history",
                    "any_history",
                ],
                ["train", 27, 23, 12, 7, 6, 6, 4, 8],
                ["validation", 16, 12, 6, 4, 4, 2, 1, 3],
                ["test", 15, 9 if mismatched else 10, 0 if all_negative else 4, 4, 3, 3, 1, 4],
            ]
        )
    _write_receipt(directory)
    write_report(directory)
    return tuple(
        (directory / name).read_text(encoding="utf-8") for name in ("report.md", "guide_table.tex")
    )


def _write_receipt(directory):
    provenance = {
        "source": {"row_count": 60, "source_uri": "https://example.org/guide/versions/2"},
        "fit": {"seed": 42, "gpu_name": "Synthetic GPU"},
        "observations": {"observed_incidents": 58, "valid_observation_rows": 59},
        "observations_scored": 15,
        "protocol_sha256": "a" * 64,
        "predictions_sha256": "b" * 64,
    }
    (directory / "receipt.json").write_text(json.dumps(provenance), encoding="utf-8")


def test_report_separates_pooled_leader_from_competitive_queue_leader(tmp_path):
    report, tex = _result(tmp_path)

    assert "Temporal graph neural had the highest pooled AP (0.8611)" in report
    assert "Temporal graph neural had the highest macro AP (0.8889)" in report
    assert "Competitive-workload reversal" in report
    assert "History XGBoost (0.4000)" in report
    assert "Temporal graph neural (0.2000)" in report
    assert "interval is above zero" in report
    assert "4/10 positive (40.00%)" in report
    assert "5 observed test incidents lacked an eligible grade" in report
    assert "no second budget" in report
    assert "no host-to-host path" in report
    assert "Source rows (CSV data records): 60" in report
    assert "https://example.org/guide/versions/2" in report
    assert "Rows usable for observations: 59" in report
    assert "Synthetic GPU" in report
    assert "a" * 64 in report and "b" * 64 in report
    assert r"\begin{tabular}" in tex and r"\end{tabular}" in tex
    assert "Temporal graph neural & 0.8611" in tex


def test_report_identifies_tie_and_does_not_claim_superiority(tmp_path):
    report, _ = _result(tmp_path, tied=True)

    assert "The highest pooled AP (0.8611) was tied" in report
    assert "includes zero" in report
    assert "protocol does not support a graph-superiority claim" in report
    assert "Competitive-workload reversal" not in report


def test_report_preserves_unavailable_ap_and_uncertainty(tmp_path):
    report, tex = _result(tmp_path, all_negative=True)

    assert "Pooled AP was unavailable" in report
    assert "Macro AP was unavailable" in report
    assert "No paired interval was available" in report
    assert "Temporal graph neural & --" in tex


def test_report_rejects_results_that_do_not_match_the_test_cohort(tmp_path):
    with pytest.raises(ValueError, match="test cohort"):
        _result(tmp_path, mismatched=True)
    assert not (tmp_path / "report.md").exists()

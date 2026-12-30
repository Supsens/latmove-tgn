import csv
import json

import pytest

from results_final_delivery.audit_scenario_holdouts import build, curve_ap


def test_pr_steps_use_right_recall_drop_not_trapezoid():
    assert curve_ap([0.5, 1, 1], [1, 0.5, 0]) == 0.75
    with pytest.raises(ValueError):
        curve_ap([0.5, 1, 1], [0.5, 1, 0])


def test_both_streams_and_all_matched_cells(tmp_path):
    out = tmp_path / "fresh"
    build(out)
    result = list(csv.DictReader((out / "comparison.csv").open()))
    assert len(result) == 10
    assert {int(row["cells"]) for row in result} == {20}
    receipt = json.loads((out / "receipt.json").read_bytes())
    assert receipt["indexed_cells"] == 200
    assert receipt["pr_curves_checked"] == 96
    assert len([row for row in result if row["mean_average_precision"] == ""]) == 2
    assert all(
        not row["mean_average_precision"] and row["conflicting_curves"] == "12"
        for row in result
        if row["arm"] == "star_tgn"
    )
    with pytest.raises(FileExistsError):
        build(out)

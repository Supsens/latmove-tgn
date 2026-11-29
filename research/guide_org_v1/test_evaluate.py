import json

import numpy as np
import pandas as pd
import pytest
from sklearn.metrics import average_precision_score

from research.guide_org_v1.evaluate import evaluate


def _meta(
    org: list[str],
    times: list[int],
    y: list[int],
    lateral: list[bool],
) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "org": org,
            "incident": np.arange(len(y)),
            "decision_time": times,
            "lateral": lateral,
            "y": y,
        }
    )


def test_pooled_and_macro_ap_use_their_distinct_populations(tmp_path):
    meta = _meta(
        ["A"] * 8 + ["B"],
        [0, 1, 2, 3, 4, 5, 28_800, 28_801, 0],
        [1, 0, 0, 0, 0, 1, 1, 0, 1],
        [False] * 9,
    )
    descending = np.arange(9, 0, -1) / 10
    summary = evaluate(meta, {"first": descending, "perfect": meta.y.to_numpy()}, tmp_path)

    assert summary["ranking"] == ["perfect", "first"]
    assert summary["winner"] == "perfect"
    assert summary["prevalence"] == pytest.approx(4 / 9)
    assert summary["macro_ap_organizations"] == 1
    comparison = pd.read_csv(tmp_path / "comparison.csv").set_index("arm")
    assert comparison.loc["first", "ap"] == pytest.approx((1 + 2 / 6 + 3 / 7 + 4 / 9) / 4)
    assert comparison.loc["first", "auroc"] == pytest.approx(7 / 20)
    assert comparison.loc["first", "macro_ap"] == pytest.approx((1 + 2 / 6 + 3 / 7) / 3)
    per_org = pd.read_csv(tmp_path / "per_org.csv").set_index(["arm", "org"])
    assert per_org.loc[("first", "B"), "ap"] == 1
    assert np.isnan(per_org.loc[("first", "B"), "auroc"])
    json.dumps(summary, allow_nan=False)


def test_budget_counts_small_shifts_but_lateral_uses_the_existing_selection(tmp_path):
    meta = _meta(
        ["A"] * 8 + ["B"],
        [0, 1, 2, 3, 4, 28_799, 28_800, 57_599, 0],
        [1, 0, 0, 0, 0, 1, 1, 0, 1],
        [False, True, False, False, False, True, True, False, True],
    )
    summary = evaluate(meta, {"arm": np.arange(9, 0, -1) / 10}, tmp_path)
    point = summary["comparison"][0]

    assert (point["shifts"], point["reviewed"], point["hits"]) == (3, 8, 3)
    assert point["precision"] == pytest.approx(3 / 8)
    assert point["recall"] == pytest.approx(3 / 4)
    assert (point["competitive_shifts"], point["competitive_incidents"]) == (1, 6)
    assert (point["competitive_reviewed"], point["competitive_hits"]) == (5, 1)
    assert point["competitive_precision"] == pytest.approx(1 / 5)
    assert point["competitive_recall"] == pytest.approx(1 / 2)

    lateral = pd.read_csv(tmp_path / "lateral.csv").iloc[0]
    assert (lateral["incidents"], lateral["positives"], lateral["reviewed"], lateral["hits"]) == (
        4,
        3,
        3,
        2,
    )
    assert lateral["ap"] == pytest.approx((1 / 2 + 2 / 3 + 3 / 4) / 3)
    assert lateral["recall"] == pytest.approx(2 / 3)


def test_tied_scores_use_the_same_stable_nonlexical_selection_for_each_arm(tmp_path):
    meta = _meta(["Tie"] * 6, [0] * 6, [0, 0, 0, 1, 0, 0], [False] * 6)
    meta["incident"] = list("abcdef")
    first = evaluate(meta, {"alpha": np.full(6, 0.5), "beta": np.full(6, 0.6)}, tmp_path)
    second = evaluate(
        meta.sample(frac=1, random_state=2),
        {"beta": np.full(6, 0.6), "alpha": np.full(6, 0.5)},
        tmp_path,
    )

    # SHA-256 of compact JSON ["Tie", incident] leaves "d" last, unlike label sorting.
    assert [row["hits"] for row in first["comparison"]] == [0, 0]
    assert [row["ap"] for row in first["comparison"]] == pytest.approx([1 / 6, 1 / 6])
    assert first["winner"] is None
    assert first["leaders"] == ["alpha", "beta"]
    assert first == second


def test_all_negative_or_empty_lateral_subgroups_report_unavailable_metrics(tmp_path):
    meta = _meta(["A", "A"], [0, 1], [0, 0], [False, False])
    summary = evaluate(meta, {"arm": np.array([0.7, 0.3])}, tmp_path)

    assert summary["winner"] is None
    assert summary["ranking"] == []
    assert summary["macro_ap_organizations"] == 0
    assert summary["comparison"][0]["ap"] is None
    assert summary["comparison"][0]["auroc"] is None
    assert summary["comparison"][0]["macro_ap"] is None
    assert summary["comparison"][0]["recall"] is None
    assert summary["comparison"][0]["precision"] == 0
    assert summary["lateral"][0]["ap"] is None
    assert summary["lateral"][0]["incidents"] == 0
    assert summary["lateral"][0]["precision"] is None


def test_paired_cluster_bootstrap_matches_resampling_entire_orgs_with_duplicates(tmp_path):
    meta = _meta(
        ["A", "A", "B", "B", "B", "C", "C"],
        [0] * 7,
        [1, 1, 0, 0, 0, 0, 1],
        [False] * 7,
    )
    scores = {
        "temporal_gnn": np.array([0.1, 0.2, 0.2, 0.3, 0.6, 0.6, 0.9]),
        "history_xgb": np.array([0.2, 0.8, 0.2, 0.4, 0.6, 0.4, 0.8]),
        "static_mlp": np.array([0.1, 0.2, 0.2, 0.3, 0.6, 0.6, 0.9]),
        "static_xgb": np.array([0.2, 0.1, 0.3, 0.4, 0.6, 0.1, 0.1]),
    }
    summary = evaluate(meta, scores, tmp_path)
    reported = pd.read_csv(tmp_path / "uncertainty.csv").set_index(["left", "right"])
    assert reported.index.tolist() == [
        ("temporal_gnn", "history_xgb"),
        ("temporal_gnn", "static_mlp"),
        ("history_xgb", "static_xgb"),
    ]
    # Tiny, independent oracle physically concatenates complete organization clusters.
    org_rows = [np.array([0, 1]), np.array([2, 3, 4]), np.array([5, 6])]
    labels = meta.y.to_numpy()
    rng = np.random.default_rng(20_261_125)
    draws = []
    for org_indices in rng.integers(0, 3, size=(500, 3)):
        rows = np.concatenate([org_rows[index] for index in org_indices])
        if np.unique(labels[rows]).size == 2:
            draws.append(
                {
                    name: average_precision_score(labels[rows], score[rows])
                    for name, score in scores.items()
                }
            )

    assert len(draws) < 500
    for left, right in reported.index:
        draw_deltas = [draw[left] - draw[right] for draw in draws]
        interval = np.quantile(draw_deltas, [0.025, 0.975])
        record = reported.loc[left, right]
        estimate = average_precision_score(labels, scores[left]) - average_precision_score(
            labels, scores[right]
        )
        assert record["estimate"] == pytest.approx(estimate)
        assert record["ci_lower"] == pytest.approx(interval[0])
        assert record["ci_upper"] == pytest.approx(interval[1])
        assert record["valid_draws"] == len(draws)
        assert record["draws"] == 500
        assert record["organizations"] == 3
        assert record["seed"] == 20_261_125
    assert summary["uncertainty"][1]["ci_lower"] == 0.0
    assert summary["uncertainty"][1]["ci_upper"] == 0.0


@pytest.mark.parametrize(
    "score",
    [
        np.array([0.3]),
        np.array([[0.3], [0.4]]),
        np.array([0.3, np.nan]),
        np.array([0.3, np.inf]),
        np.array([0.3, 1.01]),
        np.array([-0.01, 0.3]),
    ],
)
def test_rejects_invalid_or_unaligned_predictions(tmp_path, score):
    meta = _meta(["A", "A"], [0, 1], [0, 1], [False, False])
    with pytest.raises(ValueError, match="scores"):
        evaluate(meta, {"arm": score}, tmp_path)
    assert not list(tmp_path.iterdir())


def test_rejects_duplicate_org_and_incident_but_accepts_same_incident_in_other_org(tmp_path):
    meta = _meta(["A", "B"], [0, 1], [0, 1], [False, False])
    meta["incident"] = "same"
    scores = {"arm": np.array([0.3, 0.4])}
    assert evaluate(meta, scores, tmp_path)["incidents"] == 2

    meta["org"] = "A"
    with pytest.raises(ValueError, match="duplicate"):
        evaluate(meta, scores, tmp_path)

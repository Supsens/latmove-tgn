from latmove_tgn.reporting.tables import mark_best_rows


def test_best_markers_respect_metric_direction() -> None:
    rows = [
        {"model_name": "a", "f1_mean": 0.8, "false_alerts_mean": 200.0},
        {"model_name": "b", "f1_mean": 0.7, "false_alerts_mean": 100.0},
    ]
    marked = mark_best_rows(rows)
    assert marked[0]["best_f1"] is True
    assert marked[1]["best_f1"] is False
    assert marked[0]["best_false_alerts"] is False
    assert marked[1]["best_false_alerts"] is True

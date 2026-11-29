import importlib.util
from pathlib import Path


def test_frozen_panel_selection_is_label_blind_and_unique():
    import numpy as np
    script = Path(__file__).with_name("panel.py")
    assert script.exists(), "missing free-CPU panel selection implementation"
    spec = importlib.util.spec_from_file_location("panel", script)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    expected = np.sort(np.random.Generator(np.random.PCG64(20261124)).choice(90000, 512, replace=False))
    actual = mod.panel_indices(90000)
    assert np.array_equal(actual, expected)
    assert np.all(np.diff(actual) > 0)
    import pytest
    with pytest.raises(ValueError):
        mod.panel_indices(89999)


def test_scorecard_rejects_incomplete_misaligned_or_nonfinite_evidence():
    import pytest
    import polars as pl
    script = Path(__file__).with_name("score_panel.py")
    assert script.exists(), "missing panel score audit"
    spec = importlib.util.spec_from_file_location("score_panel", script)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    keys = pl.DataFrame({"event_id":["a","b"],"timestamp":[4,5],"label":[1,0]})
    pred = keys.with_columns(pl.Series("score",[.2,.8]))
    assert mod.checked_scores(keys,pred,"score").tolist() == [.2,.8]
    for invalid in (pred.head(1),pred.reverse(),pred.with_columns(pl.lit(float("nan")).alias("score"))):
        with pytest.raises(ValueError):
            mod.checked_scores(keys,invalid,"score")


def test_relocated_raw_prediction_paths_use_new_project_only(tmp_path):
    import pytest
    script = Path(__file__).with_name("score_panel.py")
    spec = importlib.util.spec_from_file_location("score_panel", script)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert hasattr(mod,"relocated_prediction"), "persisted machine-specific paths block a relocated replay"
    expect = tmp_path/"graph"/"arms"/"tgn"/"test_predictions.parquet"
    assert mod.relocated_prediction(tmp_path,r"C:\Elsewhere\cloud\raw\graph\arms\tgn\test_predictions.parquet") == expect
    with pytest.raises(ValueError):
        mod.relocated_prediction(tmp_path,r"C:\Elsewhere\..\untrusted\test_predictions.parquet")

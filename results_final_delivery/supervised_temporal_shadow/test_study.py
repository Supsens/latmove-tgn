import numpy as np
import polars as pl
import pytest


def test_frozen_tie_rule_and_missed_inclusive_metrics():
    from results_final_delivery.supervised_temporal_shadow.study import budget_rule, metrics
    rule = budget_rule(np.array([.1] * 1997 + [.7, .7, .9]))
    assert (rule.threshold, rule.threshold_semantics) == (.7, "strict")
    out = metrics(np.array([1, 1, 0, 0]), np.array([.7, .8, .8, .1]), rule)
    assert (out["matches"], out["misses"], out["unmatched"], out["alerts"]) == (1, 1, 1, 2)
    assert out["recall"] == .5 and out["precision"] == .5


def test_history_tree_observes_role_and_age_but_row_controls_do_not():
    from results_final_delivery.supervised_temporal_shadow.network import Vocabulary, encode
    from results_final_delivery.supervised_temporal_shadow.study import tree_inputs
    from results_final_delivery.supervised_temporal_shadow.test_network import events
    a = events()
    b = a.with_columns(pl.col("timestamp") * 30)
    v = Vocabulary.fit(a)
    x, y = encode(a, v), encode(b, v)
    np.testing.assert_array_equal(tree_inputs(x, [2], False), tree_inputs(y, [2], False))
    assert not np.array_equal(tree_inputs(x, [2], True), tree_inputs(y, [2], True))


def test_checked_input_rejects_tamper_and_missing_truth(tmp_path):
    from results_final_delivery.supervised_temporal_shadow.study import checked_partition
    from results_final_delivery.supervised_temporal_shadow.test_network import events
    import hashlib
    f = tmp_path / "bad.parquet"
    events().write_parquet(f)
    with pytest.raises(ValueError):
        checked_partition(f, "0"*64, labeled=False)
    with pytest.raises(ValueError):
        checked_partition(f, hashlib.sha256(f.read_bytes()).hexdigest(), labeled=True)

import polars as pl
import pytest


def test_rarity_is_directed_and_excludes_equal_time_and_target_rows() -> None:
    from scripts.run_mentor_fusion import training_pair_rarity

    train = [(1, "a", "b"), (3, "a", "b"), (3, "b", "a")]
    target = [(1, "a", "b"), (3, "a", "b"), (3, "b", "a"), (4, "a", "b"), (4, "b", "a")]
    assert training_pair_rarity(train, target) == pytest.approx([1, 1 / 2, 1, 1 / 3, 1 / 2])


def test_fusion_combines_average_ranks_at_fixed_equal_weights() -> None:
    from scripts.run_mentor_fusion import fixed_rank_fusion

    assert fixed_rank_fusion([10, 10, 40, 20], [2, 3, 1, 3]) == pytest.approx(
        [0.3125, 0.5, 0.5, 0.6875]
    )


def test_alignment_keeps_exact_order_and_rejects_labels_that_disagree() -> None:
    from scripts.run_mentor_fusion import select_matched

    reference = pl.DataFrame({"event_id": [2, 1], "timestamp": [10, 20], "label": [0, 1]})
    prepared = pl.DataFrame({"event_id": [1, 2, 3], "timestamp": [20, 10, 30], "label": [1, 0, 0]})
    assert select_matched(prepared, reference).equals(reference)
    with pytest.raises(ValueError, match="ordered keys or labels"):
        select_matched(prepared.with_columns(pl.lit(0).alias("label")), reference)

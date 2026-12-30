import polars as pl
import pytest

from results_final_delivery.multisite_paths.audit import (
    RawMember,
    canonical_identity,
    comparison_rows,
    evaluate,
    make_truth,
)


def test_changed_event_direction_or_position_fails_identity_check():
    rows = ([1, 2], [100, 100], [1, 0], ["a", "b"], ["b", "c"])
    names = ("event_id", "timestamp", "label", "source_host", "destination_host")
    observed = pl.DataFrame(dict(zip(names, rows, strict=True)))
    canonical_identity(observed, observed)
    with pytest.raises(ValueError, match="identity"):
        canonical_identity(observed, observed.reverse())
    with pytest.raises(ValueError, match="identity"):
        canonical_identity(observed, observed.with_columns(pl.lit("other").alias("source_host")))


def test_development_crossing_and_self_auth_excluded_from_truth():
    raw = [
        RawMember("cross", 1, 3, "a", "a"),
        RawMember("cross", 2, 10, "a", "b"),
        RawMember("kept", 3, 10, "c", "c"),
        RawMember("kept", 4, 12, "a", "b"),
        RawMember("kept", 5, 14, "b", "c"),
        RawMember("only-loop", 6, 14, "c", "c"),
    ]
    truth, counts = make_truth(raw, 10)
    assert truth.select("event_id", "position", "strict_contiguous").rows() == [
        (4, 1, True),
        (5, 2, True),
    ]
    assert "kept" not in truth["chain"].to_list()
    assert counts["test_chains_spanning_development"] == 1
    assert counts["test_only_chains_without_directed_edges"] == 1
    assert counts["test_only_self_loops"] == 2


def test_metrics_separate_misses_first_edges_ties_and_multi_edge_support():
    raw = [
        RawMember("a", 1, 10, "x", "y"),
        RawMember("a", 3, 12, "y", "z"),
        RawMember("b", 2, 11, "v", "w"),
        RawMember("b", 4, 11, "w", "y"),
        RawMember("c", 5, 14, "x", "y"),
        RawMember("d", 6, 15, "w", "z"),
    ]
    truth, _ = make_truth(raw, 10)
    canonical = pl.DataFrame(
        {
            "event_id": [1, 2, 4, 3, 5, 6, 7],
            "timestamp": [10, 11, 11, 12, 14, 15, 15],
            "label": [1, 1, 1, 1, 1, 1, 0],
        }
    )
    flags = (
        canonical.select("event_id", "timestamp")
        .with_columns(pl.Series("flag", [False, True, True, True, True, False, True]))
        .reverse()
    )
    summary = evaluate(truth, canonical, flags)
    assert summary["test_alerts"] == 5
    assert summary["any_edge_alerted"] == 3
    assert summary["missed_chains"] == 1
    assert summary["macro_edge_overlap"] == 0.625
    assert (summary["first_edge_alerted"], summary["first_edge_denominator"]) == (1, 3)
    assert summary["all_members_alerted"] == 2
    assert (summary["all_alerted_strict_order"], summary["strict_order_denominator"]) == (1, 3)
    assert (
        summary["multi_edge_all_alerted_strict_order"],
        summary["multi_edge_strict_order_denominator"],
    ) == (0, 1)
    assert (summary["median_hit_delay_seconds"], summary["delay_denominator"]) == (0, 3)


def test_no_outcome_until_the_complete_cutoff_decisions_are_aligned():
    truth, _ = make_truth([RawMember("a", 1, 10, "x", "y")], 10)
    canonical = pl.DataFrame({"event_id": [1, 2], "timestamp": [10, 10], "label": [1, 0]})
    flags = canonical.select("event_id", "timestamp").with_columns(
        pl.Series("flag", [False, False])
    )
    with pytest.raises(ValueError, match="ledger"):
        evaluate(truth, canonical, flags[:1])
    with pytest.raises(ValueError, match="ledger"):
        evaluate(truth, canonical, pl.concat([flags[:1], flags[:1]]))
    with pytest.raises(ValueError, match="ledger"):
        evaluate(truth, canonical, flags.with_columns(pl.lit(11).alias("timestamp")))
    summary = evaluate(truth, canonical, flags)
    assert summary["missed_chains"] == 1
    assert summary["median_hit_delay_seconds"] is None


def test_published_truth_continuity_is_not_created_by_full_retrieval():
    raw = [RawMember("group", 1, 10, "x", "y"), RawMember("group", 2, 11, "v", "w")]
    truth, counts = make_truth(raw, 10)
    assert counts["strict_contiguous_multi_edge_chains"] == 0
    canonical = pl.DataFrame({"event_id": [1, 2], "timestamp": [10, 11], "label": [1, 1]})
    ledger = canonical.with_columns(pl.Series("flag_arm", [True, True]))
    (row,) = comparison_rows(truth, canonical, {"test_regime": ledger}, arms=("arm",))
    assert (row["regime"], row["arm"], row["multi_edge_all_alerted_strict_order"]) == (
        "test_regime",
        "arm",
        1,
    )
    assert row["strict_host_contiguous_denominator"] == 0
    assert row["strict_host_contiguous_all_members_alerted"] is None
    with pytest.raises(ValueError, match="label"):
        comparison_rows(
            truth,
            canonical,
            {"test_regime": ledger.with_columns(pl.lit(0).alias("label"))},
            arms=("arm",),
        )

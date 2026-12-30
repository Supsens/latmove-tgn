"""Forks in source identity, keys or chronology must fail closed."""
import polars as pl
import pytest

from results_final_delivery.logistic_tgn_fusion import loaders


def sample():
    return pl.DataFrame({"event_id": [4, 8, 9], "timestamp": [1, 2, 2], "label": [0, 1, 0]})


def test_reject_permuted_ties_and_altered_model_keys():
    keys = sample()
    pred = keys.with_columns(pl.Series("anomaly_score", [.2, .8, .6]))
    for wrong in (pred[[0, 2, 1]], pred.head(2), pred[[0, 1, 1]],
                  pred.with_columns((1 - pl.col("label")).alias("label")),
                  pred.with_columns(pl.col("timestamp") + 1),
                  pred.with_columns(pl.col("timestamp").cast(pl.Float64))):
        with pytest.raises(ValueError, match="identit"):
            loaders.combine(keys, {"lr": pred, "tgn": wrong, "xgb": pred})
    for invalid in (None, float("nan"), 1.001):
        with pytest.raises(ValueError, match="score"):
            loaders.combine(keys, {"lr": pred, "tgn": pred,
                                    "xgb": pred.with_columns(pl.Series("anomaly_score", [.2, invalid, .6]))})


def test_cross_split_chronology_ids_and_nonbinary_labels():
    keys = sample()
    later = keys.with_columns(pl.col("timestamp") + 10, pl.col("event_id") + 100)
    loaders.check_partitions([keys, later], [(3, 1), (3, 1)])
    for wrong in (later.with_columns(pl.col("timestamp") - 10), later.with_columns(pl.col("event_id") - 100),
                  later[[0, 1, 1]], later.with_columns(pl.Series("label", [2, -1, 0])),
                  later.with_columns(pl.Series("label", [0, None, 1]))):
        with pytest.raises(ValueError):
            loaders.check_partitions([keys, wrong], [(3, 1), (3, 1)])


def test_wrong_source_hash_rejected(tmp_path):
    path = tmp_path / "source"
    path.write_bytes(b"modified")
    with pytest.raises(ValueError, match="digest"):
        loaders.checked_file(path, "0" * 64)


@pytest.mark.parametrize("study,counts,expected", [
    ("lanl", [(100052, 52), (250050, 50)],
     {"lr": .010397866567652927, "tgn": .0018706191257306611, "xgb": .6316677708218162}),
    ("external", [(18109, 8523), (90000, 42300)],
     {"lr": .7915196901326927, "tgn": .48270559084832204, "xgb": .9629041153376633}),
])
def test_complete_studies_retain_archived_baselines(study, counts, expected):
    validation, test, provenance = loaders.load(study)
    assert provenance["archived_test_ap"] == expected
    assert provenance["clock_unit"] == "second"
    for frame, (count, positives) in zip([validation, test], counts, strict=True):
        assert frame.columns == ["event_id", "timestamp", "label", "lr", "tgn", "xgb"]
        assert frame.height == frame["event_id"].n_unique() == count
        assert frame["label"].sum() == positives
        assert frame["timestamp"].is_sorted()

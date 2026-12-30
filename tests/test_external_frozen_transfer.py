import polars as pl
import pytest


def test_transfer_numeric_design_never_uses_metadata_and_preserves_feature_order():
    from results_tgn_jev_study.external_public.transfer.frozen_lr import FEATURES, design
    payload = {name:[float(i)] for i,name in reversed(list(enumerate(FEATURES)))}
    base = pl.DataFrame({**payload, "label":[1], "event_id":[871]})
    assert design(base).tolist() == [list(map(float,range(11)))]
    assert design(base.with_columns(pl.lit(0).alias("label"))).tolist() == design(base).tolist()
    with pytest.raises(ValueError):
        design(base.drop(FEATURES[2]))
    with pytest.raises(ValueError):
        design(base.with_columns(pl.lit(float("nan")).alias(FEATURES[4])))

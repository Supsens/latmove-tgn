import numpy as np
import polars as pl
import pytest

from scripts.multisite_evaluation import checked_join, summarize, integer_clock


def test_join_rejects_shuffled_reference_keys_even_with_same_row_count():
    events=pl.DataFrame({"event_id":[8,3]}); refs=pl.DataFrame({"event_id":[8,3],"label":[0,1]})
    assert checked_join(events,refs)["label"].to_list()==[0,1]
    with pytest.raises(ValueError):
        checked_join(events,refs.reverse())


def test_one_class_no_ranking_and_tied_scores_get_group_AP():
    s=np.array([.9,.9,.1,.1])
    assert summarize([1,0,0,1],s,.9,"strict")["average_precision"]==.5
    assert summarize([1,0,0,1],s,.9,"inclusive")["matches"]==1
    assert summarize([1,1,1,1],s,.5,"strict")["average_precision"] is None


def test_clock_rejects_partial_or_undocumented_numeric_units():
    import datetime as dt
    assert integer_clock(pl.DataFrame({"timestamp":[dt.datetime(2026,1,1,0,0,1,250000)]}))["timestamp"][0]==1767225601
    with pytest.raises(ValueError):
        integer_clock(pl.DataFrame({"timestamp":[1.25]}))

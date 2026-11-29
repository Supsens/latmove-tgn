import pytest

from scripts.fresh_transfer_publication import verified_rows


def rows():
    return [dict(arm=a, events=10, positives=2, alerts=0, matches=0, unmatched=0, misses=2,
                 average_precision=v, rank=rank) for a,v,rank in (
        ("graph",.5,2),("neural_no_graph",.6,1),("logistic",.5,2),
        ("xgb_history",.3,4),("xgb_current",.2,5))]


def test_complete_identical_cohort_ranks_counts_and_ties():
    assert [x["rank"] for x in verified_rows(rows())] == [2,1,2,4,5]
    for field,value in (("rank",1),("events",11),("matches",1),("positives",0),("average_precision","nan")):
        mutated=rows()
        mutated[0][field]=value
        with pytest.raises(ValueError):
            verified_rows(mutated)
    with pytest.raises(ValueError):
        verified_rows(rows()[:-1])

import numpy as np
import pytest

from . import readout as r


def test_ties_compete_and_zero_positive_is_not_zero_accuracy():
    labels=np.array([1,0,0])
    a=np.array([0.3,0.3,0.1])
    b=np.array([0.2,0.9,0.8])
    out=r.metrics(labels,{"graph":a,"copy":a,"other":b},
                  {"graph":a>=0.3,"copy":a>=0.3,"other":b>=0.8})
    m=out["graph"]
    assert m["average_precision"]==0.5 and m["competition_rank_by_ap"]==1
    assert out["copy"]["competition_rank_by_ap"]==1 and out["other"]["competition_rank_by_ap"]==3
    assert [m["best_positive_rank_low"],m["best_positive_rank_high"]]==[1,2]
    assert m["flagged_positive"]==1 and m["flagged_reference"]==1
    null=r.metrics(np.array([0,0,0]),{"graph":a},{"graph":a>=0.3})["graph"]
    assert null["average_precision"] is None and null["competition_rank_by_ap"] is None
    assert null["flagged"]==2
    with pytest.raises(ValueError):
        r.metrics(labels,{"graph":np.array([float("nan")]*3)},{"graph":a>=0.3})

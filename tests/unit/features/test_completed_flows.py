import numpy as np
import pytest
from latmove_tgn.features.completed_flows import FlowRecord, CompletedFlowContext


def test_flow_totals_available_only_strictly_after_completion():
    flow=FlowRecord(10,20,'A','B',6,5,500)
    state=CompletedFlowContext([flow],available=True)
    assert state.features('A','B',30)[1] == 0
    assert state.features('A','B',31)[1] == 1
    assert state.features('A','B',31)[2] == 5
    assert state.features('A','B',31)[3] == 500
    assert state.features('A','B',91)[1] == 0
    assert state.features('A','B',91)[8] == 1


def test_missing_source_is_distinct_from_zero_flow_coverage():
    missing=CompletedFlowContext([],available=False).features('A','B',100)
    empty=CompletedFlowContext([],available=True).features('A','B',100)
    assert missing[0] == 0 and empty[0] == 1
    assert np.isfinite(missing).all()
    assert (missing[1:] == empty[1:]).all()


def test_completion_order_and_future_move():
    early=CompletedFlowContext([FlowRecord(1,1,'A','B',17,10,20)])
    later=CompletedFlowContext([FlowRecord(1,100,'A','B',17,10,20)])
    assert early.features('A','B',10)[1] == 1
    assert later.features('A','B',10)[1] == 0
    with pytest.raises(ValueError):
        early.features('A','B',9)


def test_unseen_pair_and_shared_timestamp_reads():
    state=CompletedFlowContext([FlowRecord(1,1,'A','B',6,1,1)])
    a=state.features('A','B',10)
    assert state.features('Z','Q',10)[1] == 0
    np.testing.assert_array_equal(a,state.features('A','B',10))

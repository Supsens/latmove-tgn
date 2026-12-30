from dataclasses import replace
import pytest
from latmove_tgn.data.protocol_v3 import ProtocolV3, select_partition, audit_coverage
from tests.unit.models.neural_helpers import neural_batches


def test_whole_partition_sample_independent_of_enumeration():
    base=neural_batches()[0].events.events[0]
    events=[replace(base,event_id=i,timestamp=i,label=int(i in (1,50,99))) for i in range(100)]
    a=select_partition(events,benign_cap=10,seed=20261106)
    b=select_partition(reversed(events),benign_cap=10,seed=20261106)
    assert a == b
    assert len(a)==13 and sum(e.label for e in a)==3
    assert max(e.timestamp for e in a if not e.label)>70


def test_initial_windows_and_coverage_stop():
    protocol=ProtocolV3()
    assert protocol.partition(14*86400)=='validation'
    assert protocol.partition(21*86400)=='test'
    assert protocol.partition(30*86400) is None
    with pytest.raises(ValueError,match='coverage'):
        audit_coverage({'train':30,'validation':19,'test':22},protocol)
    audit_coverage({'train':0,'validation':20,'test':20},protocol)

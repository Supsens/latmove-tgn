import numpy as np
import polars as pl
import pytest

from scripts.multisite_training import equal_mass, halfway, block_encode, shared_vocab, split_stack


def site():
    return pl.DataFrame(dict(timestamp=[1,2,3,4],source_host=["a"]*4,destination_host=["b"]*4,
        authentication_type=["ssh"]*4,logon_type=["Network"]*4,success=[True]*4))


def test_overlapping_site_identifiers_cannot_leak_messages():
    a=site(); b=site().with_columns(pl.lit("kerberos").alias("authentication_type"))
    e=block_encode([a,b],shared_vocab([a,b]))
    assert e.index[4].max()==-1 and e.index[5].max()==4
    assert np.all(e.index[5:][e.index[5:]>=0]>=4)
    _,_,mask=e.gather(np.asarray([0,4]))
    assert not mask.any()


def test_weight_each_source_equally_despite_size_and_class_mix():
    w=equal_mass([np.array([0,0,0,1]),np.array([0,1])],balance_class=True)
    assert sum(w[:4])==pytest.approx(sum(w[4:]))
    assert w[3]/w[0]==pytest.approx(np.sqrt(3))
    assert sum(w)==pytest.approx(6)


def test_whole_tie_is_meta_only_and_no_cross_source_prefix_mix():
    assert halfway(np.array([1,2,2,2,3,4]))==4
    assert halfway(np.array([1,2,3,4]))==2
    with pytest.raises(ValueError):
        halfway(np.ones(4))
    arr=[np.arange(6),np.arange(10,14)]
    head,tail=split_stack(arr,[4,2])
    assert head.tolist()==[0,1,2,3,10,11] and tail.tolist()==[4,5,12,13]

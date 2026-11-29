import pytest
from scripts import phase3_prefix_study as study
from latmove_tgn.phase3.candidates import Edge, Proposed


def test_features_do_not_encode_identifiers_or_future_labels():
    e = [Edge("site","secret1","work","file",1,1), Edge("site","secret2","file","disk",11,11)]
    proposal = Proposed((0,1),("work","file","disk"),"opaque")
    base, extra = study.features(e,[proposal],[1.,.5],[.2,.3],[.9,.7])
    assert base.shape == (1,5)
    assert list(base[0,1:]) == pytest.approx([1,.5,.2,.3])
    assert extra.shape == (1,7)
    assert list(extra[0,-2:]) == pytest.approx([.9,.7])


def test_labels_only_complete_strict_order_and_declared_family():
    def row(n,success="1",family="allowed",pid="a"):
        return {"path_id":pid,"technique":family,"path_order":str(n),"event_id":str(n),"success":success,
                "source_host":str(n),"destination_host":str(n+1),"timestamp":str(10*n)}
    assert len(study.truth([row(1),row(2)],{"allowed"},"s").values()) == 1
    assert not study.truth([row(1),row(2),row(3,"0")],{"allowed"},"s")
    with pytest.raises(ValueError,match="family"):
        study.truth([row(1),row(2,family="unknown")],{"allowed"},"s")
    with pytest.raises(ValueError,match="order"):
        study.truth([row(1),row(3)],{"allowed"},"s")


def test_replay_projection_never_returns_reference_columns():
    import json
    cfg=json.loads(study.CONFIG.read_bytes())
    records=study.read_split("authchain-v2",cfg["evaluation_sha256"],since=cfg["evaluation_from"],telemetry_only=True)
    assert len(records)==1255 and all(set(r)==set(study.CHANNELS) for r in records)

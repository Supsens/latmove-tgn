import numpy as np

from latmove_tgn.phase3 import candidates as c
from scripts import continuity_model as model


def fixture(rows):
    edges = [c.Edge("test", f"{t}-{a}-{b}", a, b, t, t) for t,a,b,*_ in rows]
    telemetry = [dict(source_user=u, authentication_type=auth, logon_type=logon)
                 for _,_,_,u,auth,logon in rows]
    paths = c.propose(edges, c.Policy(max_hops=2)).paths
    zeros = np.zeros(len(edges))
    matrices = model.aligned_matrices(edges, paths, telemetry, zeros, zeros, zeros)
    return edges, paths, matrices


def test_missing_agreement_and_domain_normalization():
    assert model.account(r"CORP\Alice") == model.account("ALICE@corp")
    assert model.account("alice@other") != model.account("alice@corp")
    for missing in ("?", "", " ", None, "?@?", r"CORP\?"):
        assert model.account(missing) is None
    _, _, matrices = fixture([(1,"a","b","?","?",""),(2,"b","c","","?",None)])
    assert not matrices["continuity"][:,7:].any()
    _, _, matrices = fixture([(1,"a","b",r"CORP\Alice","K","Network"),(2,"b","c","alice@corp","k","network")])
    assert matrices["continuity"][0,7:].tolist() == [1]*6 + [0,0,1,0,1]


def test_context_is_strictly_prior_and_expires():
    rows = [(1,"z","a","abc","K","N"),(10,"x","a","abc","K","N"),
            (10,"a","b","abc","K","N"),(11,"b","c","abc","K","N")]
    _, paths, matrices = fixture(rows)
    i = next(i for i,p in enumerate(paths) if p.indices == (2,3))
    assert matrices["continuity"][i,-5:].tolist() == [1,0,1,0,1]
    for old_time, expected in [(1,0),(2,1)]:
        rows = [(old_time,"z","a","abc","K","N"),(1802,"a","b","abc","K","N"),
                (1802,"x","a","abc","K","N"),(1803,"b","c","abc","K","N")]
        _, paths, matrices = fixture(rows)
        i = next(i for i,p in enumerate(paths) if p.indices == (1,3))
        assert matrices["continuity"][i,-5] == expected


def test_renaming_identities_and_tied_input_order_preserves_features_and_rank():
    rows = [(1,"a","b","user","K","N"),(1,"x","b","other","K","N"),
            (2,"b","c","user","K","N"),(3,"c","d","user","K","N")]
    def summary(rows):
        edges, paths, matrices = fixture(rows)
        scores = matrices["continuity"].sum(axis=1)
        ranking = c.rank_candidates(edges, paths, scores, [0],5)
        return {p.hosts:matrices["continuity"][i].tolist() for i,p in enumerate(paths)}, [
            r.path.hosts for r in ranking.ranked]
    features, ranks = summary(rows)
    altered = [(t,a,b,{"user":"new","other":"another"}[u],auth,logon) for t,a,b,u,auth,logon in rows]
    assert summary(altered) == (features,ranks)
    assert summary([altered[1],altered[0],*altered[2:]]) == (features,ranks)

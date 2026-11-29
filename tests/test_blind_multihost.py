import pytest


def row(i, t, u, v, success=True):
    return dict(event_id=i, timestamp=t, source_host=u, destination_host=v,
                authentication_type="Unknown", logon_type="Network", success=success)


def ref(pid, *rows):
    return dict(path_id=pid, hops=[dict(source_host=r["source_host"], destination_host=r["destination_host"],
                        start=r["timestamp"], end=r["timestamp"], event_id=r["event_id"]) for r in rows])


def test_path_builder_requires_contiguity_distinct_hosts_and_strict_causality():
    from scripts.blind_multihost import proposals
    e=[row("a",0,"A","B"),row("b",0,"B","C"),row("c",3,"B","A"),row("d",5,"B","D"),
       row("e",6,"D","E"),row("f",6,"D","Z",False),row("g",90000,"E","F")]
    _, paths, _ = proposals(e,[1.]*7,0.,True,"frozen",path_limit=100)
    assert (0,3,4) in paths and (0,3) in paths
    assert not any(p[:2] in [(0,1),(0,2)] or 5 in p or p[-2:]==(4,6) for p in paths)


def test_first_and_exact_are_separate_one_to_one_and_missing_stays_in_denominator():
    from scripts.blind_multihost import evaluate
    a,b,c,d=row("a",1,"A","B"),row("b",2,"B","C"),row("c",3,"C","D"),row("d",4,"D","E")
    # Two references cannot claim the same first alert; prefix is not an exact path.
    data=evaluate([a,b,c], [ref("short",a,b),ref("long",a,b,c,d)], [0,1], [(0,1)])
    assert (data["references"],data["first_hits"],data["full_hits"],data["all_hops_observable"])==(2,1,1,1)
    assert data["full_matched"]==["short"]
    wrong=ref("other",a,b);wrong["hops"][1]["event_id"]="other"
    assert evaluate([a,b],[wrong],[0],[(0,1)])["full_hits"]==0


def test_fixed_budget_rejects_failed_and_self_and_reports_inclusive_boundary_ties():
    from scripts.blind_multihost import proposals
    e=[row("a",0,"A","B"),row("b",1,"B","C"),row("c",2,"C","C"),row("d",3,"C","D",False)]
    ids,_,audit=proposals(e,[.3,.3,1.,1.],.3,False,"one_percent")
    assert len(ids)==1 and set(ids)<={0,1} and audit["boundary_ties"]==2
    assert proposals(e,[.3,.3,1.,1.],.3,False,"frozen")[0]==[]


def test_no_reference_substitution_or_reporting_zero_paths_as_zero_recall():
    from scripts.blind_multihost import evaluate
    a,b=row("a",1,"A","B"),row("b",2,"B","C")
    failed=ref("failed",a,b); failed["hops"][1]["success"]=False
    d=evaluate([a,b],[failed],[0,1],[(0,1)])
    assert d["references"]==0 and d["excluded_failed"]==1 and d["full_recall"] is None
    with pytest.raises(ValueError):
        evaluate([a,b],[ref("invalid",b,a)],[],[])


def test_sealed_proposal_receipt_accepts_model_probability_arrays():
    import numpy as np
    from scripts.blind_multihost import proposals, pack
    _,_,audit=proposals([row("a",1,"A","B")],np.array([.5]),0.,True,"one_percent")
    assert b'"boundary_ties":1' in pack(audit)


def test_frozen_policy_does_not_report_hypothetical_queue_tie_as_selected():
    from scripts.blind_multihost import proposals
    _,_,audit=proposals([row("a",1,"A","B")],[.5],.9,True,"frozen")
    assert audit["event_alerts"]==0 and audit["chosen_at_boundary"] is None


def test_diagnostic_rank_intervals_keep_ties_and_missing_observations():
    from scripts.blind_multihost import hop_ranks
    a,b,c=row("a",1,"A","B"),row("b",2,"B","C"),row("c",3,"C","D")
    x=row("x",3,"X","Y")
    ranks=hop_ranks([a,b,x],[ref("p",a,b,c)],[.4,.9,.4])
    assert [(r["candidates"],r["best_rank_low"],r["best_rank_high"]) for r in ranks]==[(1,2,3),(1,1,1),(0,None,None)]

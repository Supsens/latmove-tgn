import polars as pl

from scripts import continuity_lanl as lanl


def test_multiple_reviewed_routes_to_one_tagged_event_receive_one_hit():
    queue = [dict(rank=1, terminal=11), dict(rank=2, terminal=11), dict(rank=3, terminal=12)]
    assert lanl.reviewed_hits(queue, {11, 12}, 2) == (2, 1)
    assert lanl.reviewed_hits(queue, {11, 12}, 5) == (3, 2)


def test_terminal_reference_accounting_with_unavailable_tag_and_repeated_routes(tmp_path):
    shift = 0
    events = pl.DataFrame({"event_id":[1,2,3,4], "timestamp":[1,2,3,4]})
    pl.DataFrame({"event_id":[2,3], "history":[.4,.7]}).write_parquet(tmp_path / "0.parquet")
    pl.DataFrame({"first":[1,1,2],"terminal":[2,3,3]}).write_parquet(tmp_path / "0_pairs.parquet")
    meta = dict(shift_start=shift,events=4,candidates=3,ranked_routes=3,available_terminals=2)
    queue = [dict(arm="history",rank=i, score=0.5,candidate_id=str(i),first=a,terminal=b)
             for i,(a,b) in enumerate([(1,3),(2,3),(1,2)],1)]
    result = lanl.evaluate(events, {2,3,4}, [(meta, queue)], tmp_path, tmp_path)
    row = result.filter(pl.col("budget")==5).row(0,named=True)
    assert (row["reviews"], row["distinct_tagged_hits"], row["available_tagged_terminals"], row["tagged_terminals"]) == (3,2,2,3)
    assert row["both_tagged_generated"] == row["both_tagged_reviews"] == 1

def test_fallback_reserves_one_slot_for_unrepresented_success():
    ordered = [(2,.9),(4,.8),(7,.6),(9,.4)]
    paths = [{"rank":i,"terminal":t} for i,t in enumerate([2,5,2,4,7],1)]
    result = lanl.fallback_queue(ordered,paths,{2,4,5,7})
    assert result["continuity_four_history_one"] == [("two_hop",t) for t in [2,5,2,4]]+[("standalone",9)]
    assert result["history_events_five"] == [("standalone",t) for t in [2,4,7,9]]

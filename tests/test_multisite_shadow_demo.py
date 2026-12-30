import polars as pl

from scripts.multisite_shadow_demo import observed_predecessors


def test_only_strictly_prior_connected_distinct_host_observations_within_one_hour():
    f=pl.DataFrame({"timestamp":[0,3601,3602,3602,3603,3603],"source_host":["z","c","d","b","late","a"],
                    "destination_host":["a","a","c","a","a","b"]})
    ids=list("012345")
    # Row 2 ends at the wrong host, row 3 would close a cycle, row 4 is simultaneous.
    assert observed_predecessors(f,ids,5)==[{"event_id":"1","seconds_before":2,"from":"c","to":"a"}]


def test_archived_case_maps_both_candidate_predecessors_but_not_accounts_to_model():
    from scripts.multisite_shadow_demo import archived_case
    ids,frame=archived_case()
    assert "account" not in frame.columns and "label" not in frame.columns
    assert [r["event_id"] for r in observed_predecessors(frame,ids,ids.index("13438830"))]==["13432410","13422420"]

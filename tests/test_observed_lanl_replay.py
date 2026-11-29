import json
import polars as pl
from scripts import observed_lanl_replay as lane


def test_selection_ties_original_seconds_and_no_proposals():
    assert lane.register([120, 130, 149, 155]) == {120:149, 150:155}
    def event(t, eid, src, dst):
        return dict(timestamp=t, event_id=eid, source_host=src, destination_host=dst, source_user="user",
               authentication_type="Kerberos", logon_type="Interactive", success=True)
    rows = [event(121,1,"a","b"),event(121,2,"b","c")]
    frozen = lane.study.replay.FrozenModel()
    fit = json.loads(lane.fit.MODEL.read_bytes())
    props, q, reps = lane.score_window(120,pl.DataFrame(rows),frozen,fit)
    assert props == q == [] and reps == {"native":[],"calibrated":[]}
    rows.append(event(122,3,"b","d"))
    props, q, reps = lane.score_window(120,pl.DataFrame(rows),frozen,fit)
    assert len(props)==1 and props[0]["first_event_id"]==1 and props[0]["terminal_event_id"]==3
    assert reps=={"native":[3],"calibrated":[3]} and len(q)==2

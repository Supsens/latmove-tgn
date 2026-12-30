import json
import numpy as np
from scripts import observed_path_fit as fit
from scripts import observed_auth_replay as study


def row(t,src,dst,eid,user="employee",outcome="success"):
    return dict(block_id=0,event_id=eid,timestamp_ns=t,source_host=src,destination_host=dst,
                principal=user,outcome=outcome,authentication_type="HMAC-SHA256")


def test_feature_open_intervals_and_prior_only():
    events = [row(1,"b","z","early"),row(2,"a","b","first"),
              row(4,"a","b","inside"),row(6,"b","p","exit"),row(6,"a","b","failed",outcome="failure"),
              row(8,"b","c","last"),row(8,"b","z","tie"),row(9,"z","b","future")]
    cand = dict(first_event_id="first",terminal_event_id="last",frozen_score=.4,account_equal=1)
    actual = fit.features(events, [cand])[0]
    np.testing.assert_allclose(actual,[.4,1,np.log1p(6/study.NS),1,1,3,0.5])
    np.testing.assert_array_equal(actual,fit.features(events[:6],[cand])[0])


def test_frozen_inference_and_calibrated_cli_contract(tmp_path):
    assert study.sha(fit.MODEL) == fit.MODEL_SHA
    rows = [row(1,"a","b","first"),row(2,"b","c","last"),row(3,"c","d","end")]
    data = tmp_path/"events.jsonl"
    data.write_text("".join(json.dumps(r)+"\n" for r in rows))
    target = tmp_path/"study"
    study.score(data,target,calibrated=True)
    ledger = study.read_csv(target/"candidates.csv")
    generated = {r["candidate_id"] for r in ledger if r["arm"]=="native"}
    fitted = [r for r in ledger if r["arm"]=="calibrated"]
    assert {r["candidate_id"] for r in fitted} == generated
    probabilities = fit.probabilities(fit.features(rows,fitted), json.loads(fit.MODEL.read_bytes()))
    np.testing.assert_array_equal(probabilities,[float(r["model_score"]) for r in fitted])
    assert json.loads((target/"seal.json").read_bytes())["calibrated_sha256"]==fit.MODEL_SHA
    truth = tmp_path/"truth.jsonl"
    truth.write_text(json.dumps(dict(block_id=0,first_event_id="first",second_event_id="last")))
    summary = study.evaluate(data,truth,target)
    assert {r["arm"] for r in summary["blocks"]} == {"legacy","native","agreement","calibrated"}
    assert next(r["common_hits"] for r in summary["paired"] if r["comparison"]=="calibrated" and r["budget"]==5)==1

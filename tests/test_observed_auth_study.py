import json

import numpy as np
import pytest

from scripts import observed_auth_replay as study


def fixture(ns, src, dst, name, user="user"):
    return dict(block_id=0, event_id=name, timestamp_ns=ns, source_host=src,
                destination_host=dst, principal=user, outcome="success",
                authentication_type="HMAC-SHA256")


@pytest.fixture(scope="module")
def frozen():
    return study.replay.FrozenModel()


def test_subsecond_order_and_original_head(frozen):
    n = study.NS
    base = 1_750_000_000*n
    rows = [fixture(base,"a","b","a"),fixture(base,"b","z","z"),
            fixture(base+1,"b","c","c"),fixture(base+2*n,"c","d","d")]
    # The original XGBoost head and its pinned portable evaluator must agree.
    legacy = [study.normalize(r, n) for r in rows]
    edges, paths, matrices, _ = study.cm.prepare_with_scorer(legacy, study.SITE,
        study.c.Policy(beam=32, max_hops=2), frozen.event_scores)
    head = study.cm.load_heads()["continuity"]
    original = head.predict_proba(matrices["continuity"])[:, 1]
    inventory = list(study.block_candidates(0, rows, frozen))
    prior = [r for r in inventory if r["arm"] == "legacy"]
    np.testing.assert_array_equal(original, [r["frozen_score"] for r in prior])
    assert [p.candidate_id for p in paths] == [r["candidate_id"] for r in prior]
    old_queue = study.c.rank_candidates(edges, paths, original,
        [edges[0].observed_at//study.c.SHIFT*study.c.SHIFT], budget=5)
    new_queue = list(study.rank_arm(prior, "legacy"))
    assert [r.path.candidate_id for r in old_queue.ranked] == [r["candidate_id"] for r in new_queue]
    native = [r for r in inventory if r["arm"] == "native"]
    pairs = {(r["first_event_id"],r["terminal_event_id"]) for r in native}
    assert ("a","c") in pairs and ("a","z") not in pairs
    assert ("a","c") not in {(r["first_event_id"],r["terminal_event_id"]) for r in prior}
    for p, q in zip(native, (r for r in inventory if r["arm"]=="agreement"), strict=True):
        assert p["candidate_id"] == q["candidate_id"] and p["frozen_score"] == q["frozen_score"]
    # Integer-second observations must produce identical scores through both paths.
    integer_rows = [rows[0], rows[1], fixture(base+n,"b","c","c"), rows[-1]]
    scores = list(study.block_candidates(0, integer_rows, frozen))
    legacy = {r["candidate_id"]:r["frozen_score"] for r in scores if r["arm"]=="legacy"}
    native = {r["candidate_id"]:r["frozen_score"] for r in scores if r["arm"]=="native"}
    assert native == legacy


def test_seal_metrics_and_changed_user(tmp_path):
    rows = [fixture(1,"a","b","a"),fixture(2,"b","c","b","other"),
            fixture(2,"j","k","j"), fixture(3,"k","l","k")]
    def lines(path, items):
        path.write_text("".join(json.dumps(r)+"\n" for r in items), encoding="utf-8")
    events, truth, out = tmp_path/"passive.jsonl", tmp_path/"truth.jsonl", tmp_path/"study"
    lines(events, rows)
    lines(truth,[dict(block_id=0, first_event_id="a", second_event_id="b")])
    study.score(events,out)
    summary = study.evaluate(events,truth,out)
    assert summary["reference_count"] == 1
    report = {r["arm"]:r for r in summary["blocks"]}
    assert report["legacy"]["hits"] == 0 and report["native"]["hits"] == 1
    assert report["agreement"]["reviews"] == 2
    assert report["agreement"]["hits"] == 1
    queued = study.read_csv(out/"queues.csv")
    winner = next(r for r in queued if r["arm"]=="agreement" and r["rank"]=="1")
    assert winner["first_event_id"]=="j"
    with (out/"queues.csv").open("a") as f:
        f.write("x")
    with pytest.raises(ValueError, match="checksum"):
        study.evaluate(events,truth,out)


def test_input_limit_and_score_publish_rollback(tmp_path, monkeypatch):
    events = tmp_path/"oversize.jsonl"
    events.write_bytes(b" " * (study.replay.MAX_LINE+1))
    with pytest.raises(ValueError, match="byte limit"):
        study.inputs(events)
    staged = tmp_path/"staged"
    staged.mkdir()
    (staged/"candidates.csv").write_text("new")
    (staged/"queues.csv").write_text("new queue")
    (tmp_path/"queues.csv").write_text("another writer")
    with pytest.raises(FileExistsError):
        study.publish_scores(staged,tmp_path)
    assert not (tmp_path/"candidates.csv").exists()
    assert (tmp_path/"queues.csv").read_text()=="another writer"
    assert not (tmp_path/"seal.json").exists()


def test_shortest_gap_ranking_uses_only_gap_and_stable_id():
    route = dict(source_host="a", relay_host="b", destination_host="c")
    rows = [dict(route, candidate_id="z", gap_ns=2),
            dict(route, candidate_id="a", gap_ns=2),
            dict(route, candidate_id="c", gap_ns=1, destination_host="d")]
    assert [r["candidate_id"] for r in study.rank_arm(rows, "shortest_gap")] == ["c", "a"]


@pytest.mark.parametrize("calibrated", [False, True])
def test_optional_shortest_gap_score_and_evaluation(tmp_path, calibrated):
    events = tmp_path / "passive.jsonl"
    rows = [fixture(1, "a", "b", "first"), fixture(3, "b", "c", "second"),
            fixture(4, "c", "d", "third")]
    events.write_text("".join(json.dumps(r)+"\n" for r in rows))
    truth = tmp_path / "receipts.jsonl"
    truth.write_text(json.dumps(dict(block_id=0, first_event_id="first", second_event_id="second")))
    out = tmp_path / "scored"
    study.score(events, out, calibrated=calibrated, shortest_gap=True)
    seal = json.loads((out / "seal.json").read_bytes())
    assert "shortest_gap" in seal["arms"]
    assert ("calibrated_sha256" in seal) == calibrated
    candidates = study.read_csv(out / "candidates.csv")
    native = [r["candidate_id"] for r in candidates if r["arm"] == "native"]
    assert [r["candidate_id"] for r in candidates if r["arm"] == "shortest_gap"] == native
    summary = study.evaluate(events, truth, out)
    assert next(r for r in summary["blocks"] if r["arm"] == "shortest_gap")["hits"] == 1
    assert any(r["comparison"] == "shortest_gap" for r in summary["paired"])

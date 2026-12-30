from latmove_tgn.phase3 import candidates as c
from scripts import nov29_paths_evaluate as evaluation
from scripts import nov29_paths_predict as prediction
import pytest
import shutil


def _hop(src, dst, start=0, end=100, **extra):
    return {"source_host": src, "destination_host": dst, "start": start, "end": end, **extra}


def test_distinguishes_individual_visibility_from_chronological_ceiling():
    e = c.Edge
    edges = [e("s", "tail-inverted", "B", "C", 1, 1), e("s", "head", "A", "B", 2, 2)]
    truth = [{"path_id": "p", "hops": [_hop("A", "B"), _hop("B", "C")]}]
    inventory = c.propose(edges)
    summary, refs, hops = evaluation.assess(edges, truth, inventory.paths, [])
    assert summary["all_hops_observable"] == 1
    assert summary["order_observable"] == summary["generated_exact"] == 0
    assert [h["compatible_rows"] for h in hops] == [1, 1]
    assert refs[0]["order_prefix"] == 1


def test_event_keys_exact_paths_are_one_to_one_exclude_failed_and_keep_unmatched_unknown():
    e = c.Edge
    edges = [e("s", "first", "A", "B", 1, 1), e("s", "tail", "B", "C", 2, 2),
             e("s", "extra", "C", "D", 3, 3)]
    truth = [
        {"path_id": "one", "hops": [_hop("A", "B", event_id="first"), _hop("B", "C", event_id="tail")]},
        {"path_id": "two", "hops": [_hop("A", "B"), _hop("B", "C")]},
        {"path_id": "failed", "hops": [_hop("A", "B"), _hop("B", "C", success=False)]},
        {"path_id": "wrong-event", "hops": [_hop("A", "B", event_id="missing"), _hop("B", "C")]},
    ]
    inventory = c.propose(edges)
    ranked = c.rank_paths(edges, inventory.paths, [0.8] * 3, [0]).ranked
    summary, refs, _ = evaluation.assess(edges, truth, inventory.paths, ranked)
    assert summary["documented_references"] == 4
    assert summary["excluded_failed"] == 1
    assert summary["completed_references"] == 3
    assert summary["path_reviews"] == 3
    assert summary["generated_exact"] == summary["ranked_exact"] == summary["reviewed_exact"] == 1
    assert summary["unmatched_reviews"] == 2
    assert summary["reviewed_exact_recall"] == 1 / 3
    assert next(row for row in refs if row["path_id"] == "wrong-event")["reviewed_prefix"] == 0


def test_empty_completed_denominator_is_na_even_when_detector_silent():
    summary, _, _ = evaluation.assess([], [], [], [])
    assert summary["path_reviews"] == 0
    assert summary["reviewed_exact_recall"] is None
    assert summary["reviewed_given_order_recall"] is None


def test_beam_audit_distinguishes_terminal_pruning_from_missing_prefix():
    e = c.Edge
    edges = [e("s", "first", "A", "B", 1, 1), e("s", "middle", "B", "C", 2, 2),
             e("s", "recent", "E", "F", 3, 3), e("s", "branch", "F", "C", 4, 4),
             e("s", "tail", "C", "D", 5, 5)]
    ref = {"path_id": "p", "hops": [_hop("A", "B"), _hop("B", "C"), _hop("C", "D")]}
    policy = c.Policy(beam=1)
    report = evaluation.beam_diagnostic(edges, ref, c.propose(edges, policy).paths, policy)
    assert report["retained_compatible_proper_prefixes"] == 1
    assert report["valid_extensions_at_terminal_event"] == 1
    assert report["valid_extension_gap_seconds"] == [3]
    assert report["retained_at_terminal_event_and_length"] == 1
    assert report["retained_compatible_exact_at_terminal_event"] == 0
    assert report["retained_start_min_lead_seconds"] == 2


def test_archival_prediction_needs_no_reference_and_detects_tampered_ranking(tmp_path):
    name = "authchain_v2_control"
    archive = tmp_path / "label_free_archive"
    source = archive / name
    source.mkdir(parents=True)
    for filename in ("event_scores.parquet", "prediction_receipt.json"):
        shutil.copyfile(prediction.ARCHIVE / name / filename, source / filename)
    result = tmp_path / "predictions"
    prediction.predict(name, result, archive)
    assert prediction.verify(result, name)["eligible_events"] == 1176
    with (result / "rankings.json").open("ab") as out:
        out.write(b"\n")
    with pytest.raises(ValueError, match="file digest mismatch"):
        prediction.verify(result, name)

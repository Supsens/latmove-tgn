"""Regression checks for the registered queue comparison and its published table."""
import csv
import json
from itertools import product

import pytest

from scripts import review_prefix_replication as replication


def test_exact_order_and_shift_budget():
    queue = [(1, ("a", "b")), (2, ("a", "c")), (1, ("b", "a")), (2, ("a", "b"))]
    refs = {("a", "b"), ("c", "a")}
    assert replication.review_counts(queue, refs, 1) == (2, 1)
    assert replication.review_counts(queue, refs, 2) == (4, 1)


def test_partition_separates_channels_and_catches_crossing(tmp_path):
    path = tmp_path / "events.csv"
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=[*replication.study.CHANNELS, "path_id"])
        writer.writeheader()
        for time in (4, 5):
            writer.writerow(dict(timestamp=time, event_id=str(time), path_id="crossing"))
    observations = replication.read_partition(path, 5, True)
    assert [row["event_id"] for row in observations] == ["5"]
    assert set(observations[0]) == set(replication.study.CHANNELS)
    with pytest.raises(ValueError, match="crosses"):
        replication.read_partition(path, 5, False)


def test_published_grid_and_sealed_anchor():
    out = replication.ROOT / "delivery/review-edition/evidence"
    receipt = json.loads((out / "replication_receipt.json").read_bytes())
    path = out / "prefix_budgets.csv"
    replication.require_digest(path, receipt["output_sha256"])
    with path.open(encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    seeds = (replication.ANCHOR, *replication.REPLICATIONS)
    arms = ("path_xgb", "path_xgb_plus_frozen_tgnn")
    assert [(int(r["seed"]), r["arm"], int(r["budget"])) for r in rows] == list(
        product(seeds, arms, replication.BUDGETS))
    for seed, arm in product(seeds, arms):
        group = [r for r in rows if int(r["seed"]) == seed and r["arm"] == arm]
        counts = [int(r["hits"]) for r in group]
        assert counts == sorted(counts)
        assert all(0 <= int(r["hits"]) <= min(int(r["reviewed"]), int(r["references"])) for r in group)
        assert all(int(r["reviewed"]) == int(r["budget"]) for r in group)
    old = json.loads((replication.ARCHIVE / "receipt.json").read_bytes())
    assert receipt["runs"][0]["prediction_sha256"] == old["prediction_sha256"]
    assert receipt["runs"][0]["prejoin_score_and_queue_sha256"]["5"] == old["prediction_and_queue_before_target_join_sha256"]


def test_paired_release_closes_and_agrees_with_primary():
    out = replication.ROOT / "delivery/review-edition/evidence"
    path = out / "paired_prefix_diagnostics.csv"
    receipt = json.loads((out / "replication_receipt.json").read_bytes())
    replication.require_digest(path, receipt["posthoc_diagnostics_sha256"])
    with path.open(encoding="utf-8") as stream:
        paired = [{k: int(v) for k, v in r.items()} for r in csv.DictReader(stream)]
    with (out / "prefix_budgets.csv").open(encoding="utf-8") as stream:
        primary = {(int(r["seed"]), int(r["budget"]), r["arm"]): r for r in csv.DictReader(stream)}
    assert [(r["seed"], r["budget"]) for r in paired] == list(
        product((replication.ANCHOR, *replication.REPLICATIONS), replication.BUDGETS))
    for r in paired:
        assert sum(r[k] for k in ("common_hits", "tree_only_hits", "graph_only_hits", "neither_hits")) == r["references"]
        for name, arm in (("tree", "path_xgb"), ("graph", "path_xgb_plus_frozen_tgnn")):
            original = primary[r["seed"], r["budget"], arm]
            assert r["available"] == int(original["available"])
            hits = r["common_hits"] + r[f"{name}_only_hits"]
            assert hits == int(original["hits"])
            assert r[f"{name}_exact_representatives"] == hits + r[f"{name}_below_budget"]
            assert r["available"] == r[f"{name}_exact_representatives"] + r[f"{name}_dedup_losses"]


def test_secondary_diagnostic_checks_event_identity_and_earlier_loss():
    a, b, c, absent = (("a", "b"), ("b", "c"), ("x", "y"), ("y", "x"))
    tree = [(1, a), (2, b)]
    graph = [(1, b), (2, c)]
    one, *rest = replication.paired_diagnostics(0, [a, b, c, absent], [a, b, c], [tree, graph])
    assert (one["common_hits"], one["tree_only_hits"], one["graph_only_hits"], one["neither_hits"]) == (0, 1, 1, 2)
    assert one["available"] == 3 and one["tree_dedup_losses"] == one["graph_dedup_losses"] == 1
    assert rest[0]["common_hits"] == 1

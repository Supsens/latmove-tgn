"""Replay retained post-validation checkpoints and fit matched static baselines offline."""
# ruff: noqa: E402

import argparse
import csv
import gzip
import hashlib
import json
import math
import sys
from dataclasses import asdict
from pathlib import Path

import numpy as np
import torch
from sklearn.metrics import average_precision_score

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from latmove_tgn.config import PathConfig
from latmove_tgn.contracts import AlertEdge, AlertThresholdRule
from latmove_tgn.datasets.scenario_adapter import ScenarioAdapter, temporal_leave_one_technique_out
from latmove_tgn.datasets.scenario_pipeline import prepare_scenario_data, scenario_event_ids
from latmove_tgn.evaluation.scenario_benchmark import _without_labels
from latmove_tgn.evaluation.thresholds import (
    apply_alert_threshold,
    select_threshold_for_alert_budget,
)
from latmove_tgn.models.base import replay_batches
from latmove_tgn.models.feature_models import XGBoostScenarioScorer
from latmove_tgn.models.graphsage import GraphSAGELinkScorer
from latmove_tgn.models.gru import GRULinkScorer
from latmove_tgn.models.tgn import TGNScorer
from latmove_tgn.paths.builder import build_paths
from results_final_delivery.audit_scenario_holdouts import FAMILIES, PINS

SEEDS = (42, 43, 44)
LOADERS = {"tgn": TGNScorer, "gru": GRULinkScorer}
METHODS = {"tgn": "TGN", "gru": "GRU", "graphsage": "GraphSAGE", "xgboost": "XGBoost"}


def check(ok, message):
    if not ok:
        raise ValueError(message)


def sha(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def fixture(version):
    slug, raw_digest, index_digest = PINS[version]
    source = ROOT / "data/scenarios" / slug / "authchain.csv"
    index = ROOT / "results_final_matrix/scenario" / f"{version}_combined_50k.csv"
    check(sha(source) == raw_digest and sha(index) == index_digest, "Fixture or matrix changed")
    ds = json.loads(source.with_name("authchain_manifest.json").read_bytes())
    with index.open(newline="") as f:
        runs = {
            (r["held_out_technique"], r["model_name"], int(r["seed"])): r for r in csv.DictReader(f)
        }
    adapter = ScenarioAdapter(source)
    adapter.ground_truth_paths()
    events = adapter.events()
    check(
        all(e.timestamp >= ds["validation_end"] for e in events if e.technique in FAMILIES),
        "Held-out event before test",
    )
    ids = scenario_event_ids(events)
    datasets = {}
    common = None
    for name in FAMILIES:
        split = temporal_leave_one_technique_out(
            events,
            name,
            train_end=ds["train_end"],
            validation_end=ds["validation_end"],
            known_techniques=tuple(ds["known_techniques"]),
        )
        if common is not None:
            check((split.train, split.validation) == common, "Family-dependent training data")
        else:
            common = split.train, split.validation
        check({e.technique for e in split.test if e.is_malicious} == {name}, "Family contamination")
        datasets[name] = prepare_scenario_data(split, ids)
    return ds, events, datasets, runs


def neural(version, row, data):
    base = ROOT / "artifacts" / f"scenario-runs-{version}" / row["run_id"]
    info = json.loads((base / "manifest.json").read_bytes())
    method = row["model_name"]
    cp = base / "checkpoint" / (method + ".bin")
    check(
        info["scenario_digest"] == PINS[version][1] and info["seed"] == int(row["seed"]),
        "Checkpoint manifest mismatch",
    )
    np.testing.assert_allclose(info["feature_mean"], data.feature_mean, atol=1e-10)
    np.testing.assert_allclose(info["feature_std"], data.feature_std, atol=1e-10)
    scorer = LOADERS[method].load(cp)
    check(
        (scorer.epochs, scorer.hidden_dim, scorer.feature_dim, scorer.learning_rate)
        == (10, 32, 11, 0.01),
        "Unregistered checkpoint architecture",
    )
    rule = AlertThresholdRule(**info["alert_threshold_rule"])
    scores = replay_batches(scorer, _without_labels(data.test))
    alerts = apply_alert_threshold(scores, rule)
    labels = [e.is_malicious for e in data.test_events]
    ap = average_precision_score(labels, scores)
    check(
        math.isclose(ap, float(row["average_precision"]), abs_tol=1e-10, rel_tol=0)
        and math.isclose(
            float(row["recall"]) * sum(labels), int(sum(alerts & labels)), abs_tol=1e-8
        )
        and math.isclose(rule.threshold, float(row["threshold"]), abs_tol=1e-12)
        and sum(alerts) == int(row["alert_count"]),
        f"Checkpoint replay differs {row['run_id']} AP={ap}, alerts={sum(alerts)}",
    )
    return (
        scores,
        alerts,
        rule,
        {
            "checkpoint": sha(cp),
            "paths": sha(base / "paths.json"),
            "manifest": sha(base / "manifest.json"),
        },
    )


def baseline(method, seed, data):
    # Both controls are static at evaluation. Combine rows for one forward pass.
    if method == "graphsage":
        model = GraphSAGELinkScorer(seed=seed, hidden_dim=32, epochs=10, learning_rate=0.01)
        model.fit(_without_labels(data.train))
        with torch.no_grad():
            embeddings = model.network(model.edge_index)
    else:
        model = XGBoostScenarioScorer(seed=seed, n_estimators=200, max_depth=4, learning_rate=0.1)
        model.estimator.set_params(n_jobs=1)
        model.fit(data.train)

    def score(batches):
        clean = _without_labels(batches)
        if method == "graphsage":
            events = [e for batch in clean for e in batch.events.events]
            src = torch.tensor([model._index(e.source_host) for e in events])
            dst = torch.tensor([model._index(e.destination_host) for e in events])
            logits = model._link_logits(embeddings, src, dst)
            return np.asarray(1.0 - torch.sigmoid(logits).numpy(), dtype=np.float64)
        return model.estimator.predict_proba(np.vstack([b.features for b in clean]))[:, 1].astype(
            float
        )

    rule = select_threshold_for_alert_budget(score(data.validation), 50000)
    return score, rule


def emitted(data, ids, scores, alerts, rule):
    edges = tuple(
        AlertEdge(
            str(ids[e.event_id]),
            e.timestamp,
            e.source_host,
            e.destination_host,
            float(s),
            rule.threshold,
            rule.threshold_semantics,
        )
        for e, s, a in zip(data.test_events, scores, alerts, strict=True)
        if a
    )
    cfg = PathConfig(min_hops=2, max_hops=5, max_gap_seconds=1800, beam_width=20)
    return [
        dict(id=p.path_id, events=list(p.event_ids), score=p.score) for p in build_paths(edges, cfg)
    ]


def evaluate(version):
    ds, events, cohorts, runs = fixture(version)
    ids = scenario_event_ids(events)
    cells = []
    for method in METHODS:
        for seed in SEEDS:
            if method not in LOADERS:
                static, rule = baseline(method, seed, cohorts[FAMILIES[0]])
            for family, data in cohorts.items():
                if method in LOADERS:
                    row = runs[family, method, seed]
                    scores, alerts, rule, provenance = neural(version, row, data)
                    provenance["run"] = row["run_id"]
                else:
                    scores = static(data.test)
                    alerts = apply_alert_threshold(scores, rule)
                    provenance = {"fit": "train only", "validation": "budget 50000 per million"}
                paths = emitted(data, ids, scores, alerts, rule)
                if method in LOADERS:
                    archived = (
                        ROOT
                        / "artifacts"
                        / ("scenario-runs-" + version)
                        / row["run_id"]
                        / "paths.json"
                    )
                    saved = json.loads(archived.read_bytes())
                    check(
                        [p["events"] for p in paths] == [p["event_ids"] for p in saved],
                        f"Path identity mismatch {row['run_id']}",
                    )
                    np.testing.assert_allclose(
                        [p["score"] for p in paths],
                        [p["score"] for p in saved],
                        rtol=1e-6,
                        atol=1e-7,
                    )
                cells.append(
                    dict(
                        method=method,
                        family=family,
                        seed=seed,
                        provenance=provenance,
                        rule=asdict(rule),
                        scores=scores.tolist(),
                        paths=paths,
                    )
                )
            print(version, method, seed, "verified", flush=True)
    index = {
        str(i): dict(
            id=e.event_id,
            time=e.timestamp,
            protocol=e.authentication_type,
            logon=e.logon_type,
            success=e.success,
            truth=e.is_malicious,
            pathId=e.path_id,
            step=e.path_order,
            **{"from": e.source_host, "to": e.destination_host},
        )
        for i, e in enumerate(events)
        if e.timestamp >= ds["validation_end"]
    }
    split = {
        name: [str(ids[e.event_id]) for e in data.test_events] for name, data in cohorts.items()
    }
    return dict(id=version, manifest=ds, events=index, split=split, cells=cells)


def write(out):
    torch.set_num_threads(1)
    out.mkdir(parents=True, exist_ok=True)
    for version in ("v2", "v1"):
        data = evaluate(version)
        text = json.dumps(data, allow_nan=False, separators=(",", ":"))
        (out / f"{version}.json.gz").write_bytes(gzip.compress(text.encode(), mtime=0))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=HERE / "results")
    write(parser.parse_args().out)

"""Reproduce the frozen two-event prefix comparison from the project root.

    python -m scripts.review_prefix_replication --out delivery/review-edition/evidence
"""
import argparse
import csv
import hashlib
import json
import platform
import struct
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import torch
from sklearn.metrics import average_precision_score
from xgboost import XGBClassifier

from latmove_tgn.datasets.authchain import AuthChainSpec, write_authchain_bundle
from latmove_tgn.phase3 import candidates as c
from scripts import multisite_training as fit
from scripts import phase3_prefix_study as study

ROOT = study.ROOT
HEADS = ROOT / "fieldwork/v1/frozen-heads"
ARCHIVE = ROOT / "results_final_delivery/phase3_prefix"
SITE = "authchain-v2"
BUDGETS = (1, 5, 10, 25, 50)
ANCHOR = 2027
REPLICATIONS = range(2028, 2036)
POLICY_SHA = "d8281e2fc30d8dde03d5f5fd7a2bc4776fc2c171544f8e10550b34305a9bf695"
MODEL_SHA = "cb391c53052fadfeb568132ac510b7784348867347bb6a7be802c6ad82e070ef"


def require_digest(path, expected):
    if study.sha(path) != expected:
        raise ValueError(f"Unexpected digest for {path.name}")


def read_partition(path, start, telemetry_only):
    selected = []
    earlier = set()
    with path.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            if int(row["timestamp"]) >= start:
                selected.append({k: row[k] for k in study.CHANNELS} if telemetry_only else row)
            elif not telemetry_only and row["path_id"]:
                earlier.add(row["path_id"])
    if not telemetry_only and earlier.intersection(r["path_id"] for r in selected):
        raise ValueError("Incident crosses the evaluation boundary")
    return selected


def seal(keys, scores, rankings, cap):
    ledger = hashlib.sha256()
    for pair, s1, s2 in zip(keys, *scores, strict=True):
        ledger.update(bytes.fromhex(pair[0]) + bytes.fromhex(pair[1]) + struct.pack("<ff", s1, s2))
    for ranking in rankings:
        for row in ranking.ranked:
            if row.rank <= cap:
                ledger.update(bytes.fromhex(row.path.candidate_id) + struct.pack("<ii", row.shift_start, row.rank))
    return ledger.hexdigest()


def review_counts(queue, references, cap):
    selected = [key for rank, key in queue if rank <= cap]
    return len(selected), len(set(selected).intersection(references))


def paired_diagnostics(seed, references, candidates, queues):
    refs = set(references)
    available = refs.intersection(candidates)
    output = []
    for budget in BUDGETS:
        row = dict(seed=seed, budget=budget, references=len(refs), available=len(available))
        matches = {}
        for name, queue in zip(("tree", "graph"), queues, strict=True):
            reps = refs.intersection(key for _, key in queue)
            hits = refs.intersection(key for rank, key in queue if rank <= budget)
            if not hits <= reps <= available <= refs:
                raise ValueError("Queue includes an exact match absent from its source stage")
            row[f"{name}_exact_representatives"] = len(reps)
            row[f"{name}_dedup_losses"] = len(available - reps)
            row[f"{name}_below_budget"] = len(reps - hits)
            matches[name] = hits
        tree, graph = matches["tree"], matches["graph"]
        row.update(common_hits=len(tree & graph), tree_only_hits=len(tree - graph),
                   graph_only_hits=len(graph - tree), neither_hits=len(refs - (tree | graph)))
        output.append(row)
    return output


def evaluate(seed, work, cfg, models, vocab, heads, anchor, audit_inputs=None):
    spec = AuthChainSpec(seed=seed, benign_events=6000, benign_chain_fraction=0.40)
    manifest = write_authchain_bundle(work, spec)
    path = work / "authchain.csv"
    if seed == ANCHOR:
        require_digest(path, cfg["evaluation_sha256"])
    start = cfg["evaluation_from"]
    rows = read_partition(path, start, True)
    policy = c.Policy(beam=cfg["beam"], max_gap=cfg["gap_seconds"], max_hops=cfg["max_hops"])
    edges, paths, matrices, keys = study.prep(rows, SITE, policy, models, vocab)
    shifts = list(range(start // c.SHIFT * c.SHIFT, manifest["end_time"], c.SHIFT))
    scores = [head.predict_proba(x)[:, 1] for head, x in zip(heads, matrices, strict=True)]
    ranks = [c.rank_candidates(edges, paths, s, shifts, max(BUDGETS)) for s in scores]
    score_hashes = [hashlib.sha256(np.asarray(s, dtype="<f4").tobytes()).hexdigest() for s in scores]
    seals = {str(k): seal(keys, scores, ranks, k) for k in (5, max(BUDGETS))}
    if seed == ANCHOR and (score_hashes != anchor["prediction_sha256"] or
                           seals["5"] != anchor["prediction_and_queue_before_target_join_sha256"]):
        raise ValueError("Historical score or top-five candidate identity regression")
    if audit_inputs is not None:
        score_rows = []
        for proposal, (first, second), tree, graph in zip(paths, keys, *scores, strict=True):
            at = edges[proposal.indices[-1]].available_at
            score_rows.append(dict(candidate_id=proposal.candidate_id, route_id=c.stable_hash(proposal.hosts),
                                   shift=at // c.SHIFT * c.SHIFT, first_id=first, second_id=second,
                                   tree_score=repr(float(tree)), graph_score=repr(float(graph))))
        study.save_csv(audit_inputs / f"{seed}-scores.csv", score_rows)

    refs = study.truth(read_partition(path, start, False), set(cfg["evaluation_families"]), SITE)
    if audit_inputs is not None:
        study.save_csv(audit_inputs / f"{seed}-references.csv",
                       [dict(first_id=first, second_id=second) for first, second in sorted(refs)])
    labels = np.array([k in refs for k in keys], dtype=int)
    records, queues = [], []
    for arm, score, rank in zip(cfg["arms"], scores, ranks, strict=True):
        queue = [(r.rank, tuple(edges[i].event_id for i in r.path.indices)) for r in rank.ranked]
        queues.append(queue)
        ap = round(float(average_precision_score(labels, score)), 8)
        for cap in BUDGETS:
            reviewed, hits = review_counts(queue, refs, cap)
            records.append(dict(seed=seed, arm=arm, budget=cap, reviewed=reviewed, hits=hits,
                                references=len(refs), candidate_ap=ap, events=len(rows), candidates=len(keys),
                                available=len(set(keys).intersection(refs)), ranked_routes=len(queue), shifts=len(shifts)))
    if seed == ANCHOR:
        with (ARCHIVE / "comparison.csv").open(encoding="utf-8") as stream:
            published = {r["arm"]: r for r in csv.DictReader(stream)}
        for row in (r for r in records if r["budget"] == 5):
            expected = published[row["arm"]]
            for field, old in (("reviewed", "reviewed"), ("hits", "exact_prefix_hits"),
                               ("references", "incident_prefixes"), ("candidate_ap", "candidate_ap")):
                if float(expected[old]) != row[field]:
                    raise ValueError(f"Historical {field} differs")
    diagnostics = paired_diagnostics(seed, refs, keys, queues)
    return records, diagnostics, dict(seed=seed, fixture_sha256=study.sha(path), prediction_sha256=score_hashes,
                         prejoin_score_and_queue_sha256=seals)


def run(out, audit_inputs=None):
    if audit_inputs is not None:
        audit_inputs.mkdir(parents=True, exist_ok=False)
    require_digest(study.CONFIG, POLICY_SHA)
    bundle = fit.OUT / "multi_source"
    require_digest(bundle / "receipt.json", MODEL_SHA)
    models, vocab, meta = fit.restore(bundle)
    cfg = json.loads(study.CONFIG.read_bytes())
    anchor = json.loads((ARCHIVE / "receipt.json").read_bytes())
    heads = []
    for arm, digest in zip(cfg["arms"], anchor["serialized_heads_sha256"], strict=True):
        model_path = HEADS / f"{arm}.ubj"
        require_digest(model_path, digest)
        head = XGBClassifier()
        head.load_model(model_path)
        head.set_params(n_jobs=1)
        heads.append(head)
    torch.set_num_threads(2)
    rows, diagnostics, receipts = [], [], []
    with TemporaryDirectory() as work:
        for seed in (ANCHOR, *REPLICATIONS):
            records, paired, receipt = evaluate(seed, Path(work) / str(seed), cfg, models, vocab, heads, anchor,
                                                audit_inputs)
            rows.extend(records)
            diagnostics.extend(paired)
            receipts.append(receipt)
            print(seed, [(r["hits"], r["references"]) for r in records if r["budget"] == 5], flush=True)
    out.mkdir(parents=True, exist_ok=True)
    study.save_csv(out / "prefix_budgets.csv", rows)
    study.save_csv(out / "paired_prefix_diagnostics.csv", diagnostics)
    source_files = [Path(__file__), Path(study.__file__), Path(fit.__file__), Path(c.__file__),
                    ROOT / "src/latmove_tgn/datasets/authchain.py", study.CONFIG, ARCHIVE / "receipt.json",
                    ARCHIVE / "comparison.csv", ROOT / "docs/superpowers/plans/2026-11-28-tracepoint-review-edition.md"]
    report = dict(anchor=ANCHOR, replication_seeds=list(REPLICATIONS), budgets=BUDGETS, primary_budget=5,
                  source_sha256={p.relative_to(ROOT).as_posix(): study.sha(p) for p in source_files},
                  event_bundle_receipt_sha256=MODEL_SHA, event_components_sha256=meta["files"],
                  head_sha256=dict(zip(cfg["arms"], anchor["serialized_heads_sha256"], strict=True)),
                  versions={p: version(p) for p in ("xgboost", "numpy", "torch", "scikit-learn", "polars")},
                  python=platform.python_version(), runs=receipts, output_sha256=study.sha(out / "prefix_budgets.csv"),
                  posthoc_diagnostics_sha256=study.sha(out / "paired_prefix_diagnostics.csv"))
    (out / "replication_receipt.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "delivery/review-edition/evidence")
    parser.add_argument("--audit-inputs", type=Path, help="New directory for synthetic candidate and reference CSVs")
    args = parser.parse_args()
    run(args.out, args.audit_inputs)

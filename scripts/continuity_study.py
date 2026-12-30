"""Fit on the registered development partition and evaluate frozen fresh AuthChain draws."""
import argparse
import csv
import hashlib
import json
import shutil
import struct
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import torch
from sklearn.metrics import average_precision_score
from xgboost import XGBClassifier

from latmove_tgn.datasets.authchain import AuthChainSpec, write_authchain_bundle
from latmove_tgn.phase3 import candidates as c
from scripts import continuity_model as model
from scripts import multisite_training as upstream
from scripts import phase3_prefix_study as study
from scripts import review_prefix_replication as old

OUT = study.ROOT / "delivery/continuity-edition/evidence"
SEEDS = range(2036, 2052)


def policy(cfg):
    return c.Policy(beam=cfg["beam"], max_gap=cfg["gap_seconds"], max_hops=2)


def components():
    old.require_digest(study.CONFIG, old.POLICY_SHA)
    bundle = upstream.OUT / "multi_source"
    old.require_digest(bundle / "receipt.json", old.MODEL_SHA)
    models, vocab, _ = upstream.restore(bundle)
    return json.loads(study.CONFIG.read_bytes()), models, vocab


def write_json(path, obj):
    path.write_text(json.dumps(obj, sort_keys=True, indent=2) + "\n", encoding="utf8")


def fit_heads(cfg, models, vocab, directory):
    directory.mkdir(parents=True, exist_ok=True)
    rows = study.read_split("authchain", cfg["development_sha256"], before=cfg["development_before"])
    _, _, matrices, keys = model.prepare(rows, "authchain", policy(cfg), models, vocab)
    refs = study.truth(rows, set(cfg["training_families"]), "authchain")
    y = np.array([k in refs for k in keys], dtype=int)
    anchor = json.loads((old.ARCHIVE / "receipt.json").read_bytes())
    hashes = {}
    for arm in model.ARM_NAMES:
        dest = directory / f"{arm}.ubj"
        head = XGBClassifier(**cfg["tree"]).fit(matrices[arm], y)
        dest.write_bytes(head.get_booster().save_raw(raw_format="ubj"))
        hashes[arm] = study.sha(dest)
        if arm in ("history", "graph"):
            i = model.ARM_NAMES.index(arm)
            old.require_digest(dest, anchor["serialized_heads_sha256"][i])
            old.require_digest(old.HEADS / (cfg["arms"][i] + ".ubj"), hashes[arm])
    receipt = dict(training_seed=2026, training_sha256=cfg["development_sha256"],
                   development_before=cfg["development_before"], training_families=cfg["training_families"],
                   training_candidates=len(keys), training_events=len(rows), training_positive_candidates=int(y.sum()),
                   tree=cfg["tree"], policy_sha256=old.POLICY_SHA, upstream_receipt_sha256=old.MODEL_SHA,
                   feature_names=model.FEATURE_NAMES, prior_window_seconds=model.WINDOW, heads_sha256=hashes,
                   matrix_sha256={k: hashlib.sha256(v.astype("<f4").tobytes()).hexdigest() for k,v in matrices.items()},
                   labels_sha256=hashlib.sha256(y.astype("u1").tobytes()).hexdigest())
    write_json(directory / "receipt.json", receipt)


def evaluate(seed, fixture, cfg, models, vocab, heads):
    manifest = write_authchain_bundle(fixture, AuthChainSpec(seed=seed, benign_events=6000, benign_chain_fraction=0.4))
    path = fixture / "authchain.csv"
    start = cfg["evaluation_from"]
    with path.open(encoding="utf8", newline="") as stream:
        rows = [{k:r[k] for k in model.FIELDS} for r in csv.DictReader(stream) if int(r["timestamp"]) >= start]
    edges, paths, matrices, keys = model.prepare(rows, old.SITE, policy(cfg), models, vocab)
    scores = model.score_heads(heads, matrices)
    shifts = list(range(start // c.SHIFT * c.SHIFT, manifest["end_time"], c.SHIFT))
    ranks = {arm:c.rank_candidates(edges, paths, s, shifts, max(old.BUDGETS)) for arm,s in scores.items()}
    seals = {}
    for arm, values in scores.items():
        h = hashlib.sha256()
        for p, key, s in zip(paths, keys, values, strict=True):
            h.update(bytes.fromhex(p.candidate_id) + bytes.fromhex(key[0]) + bytes.fromhex(key[1]) + struct.pack("<f", s))
        for row in ranks[arm].ranked:
            h.update(bytes.fromhex(row.path.candidate_id) + struct.pack("<ii",row.shift_start,row.rank))
        seals[arm] = h.hexdigest()
    receipt = dict(seed=seed, fixture_sha256=study.sha(path), prejoin_score_and_queue_sha256=seals)
    write_json(fixture / "prejoin.json", receipt)
    refs = set(study.truth(old.read_partition(path, start, False), set(cfg["evaluation_families"]), old.SITE))
    available = len(refs.intersection(keys))
    labels = [k in refs for k in keys]
    results, by_cap = [], {}
    for arm, rank in ranks.items():
        queue = [(r.rank, tuple(edges[i].event_id for i in r.path.indices)) for r in rank.ranked]
        ap = float(average_precision_score(labels,scores[arm]))
        reps = len({k for _,k in queue} & refs)
        for cap in old.BUDGETS:
            selected = [k for pos,k in queue if pos <= cap]
            found = set(selected) & refs
            by_cap[arm,cap] = found
            results.append(dict(seed=seed, arm=arm, budget=cap, shifts=len(shifts), events=len(rows),
                                candidates=len(paths), references=len(refs), available=available, ranked_routes=len(queue),
                                representatives=reps, reviewed=len(selected), hits=len(found), precision=len(found)/len(selected),
                                recall=len(found)/len(refs), ceiling=min(available,len(selected))/len(refs), candidate_ap=ap))
    paired = []
    for cap in old.BUDGETS:
        g, a, f = (by_cap[arm,cap] for arm in ("graph","agreement","continuity"))
        paired.append(dict(seed=seed, budget=cap, graph_hits=len(g), agreement_hits=len(a), continuity_hits=len(f),
                           delta=len(f)-len(g), common=len(g&f), graph_only=len(g-f), continuity_only=len(f-g)))
    return results, paired, receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--model-dir", type=Path, default=model.MODEL_DIR)
    parser.add_argument("--fit-only", action="store_true")
    parser.add_argument("--skip-fit", action="store_true")
    args = parser.parse_args()
    torch.set_num_threads(2)
    cfg, models, vocab = components()
    if not args.skip_fit:
        fit_heads(cfg, models, vocab, args.model_dir)
    if args.fit_only:
        return
    heads = model.load_heads(args.model_dir)
    fit_receipt = json.loads((args.model_dir / "receipt.json").read_bytes())
    for arm, digest in fit_receipt["heads_sha256"].items():
        old.require_digest(args.model_dir / f"{arm}.ubj", digest)
    results, pairs, receipts = [], [], []
    with TemporaryDirectory() as work:
        for seed in SEEDS:
            r, p, rec = evaluate(seed, Path(work)/str(seed), cfg, models, vocab, heads)
            results.extend(r)
            pairs.extend(p)
            receipts.append(rec)
            print(f"Sealed and evaluated {seed}", flush=True)
    args.out.mkdir(parents=True, exist_ok=True)
    study.save_csv(args.out/"synthetic_budgets.csv", results)
    study.save_csv(args.out/"synthetic_paired.csv", pairs)
    write_json(args.out/"synthetic_receipt.json", dict(primary_budget=5, seeds=list(SEEDS), budgets=old.BUDGETS,
               training=fit_receipt, draws=receipts,
               output_sha256={name:study.sha(args.out/name) for name in ("synthetic_budgets.csv","synthetic_paired.csv")}))


if __name__ == "__main__":
    main()


"""Frozen, retrospective LANL tagged-terminal retrieval from two-event review leads."""
import argparse
import hashlib
import io
import json
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import polars as pl
import torch
from sklearn.metrics import average_precision_score

from latmove_tgn.phase3 import candidates as c
from scripts import multisite_training as fit
from scripts import phase3_prefix_study as study

ROOT = study.ROOT
ARCHIVE = ROOT / "artifacts/portable/flow-20261115-v1/dataset/portable-flow-inputs.zip"
ARCHIVE_SHA = "a84ce7d6e3263bd0c134a23825e994f3cfc650538796dcc693d338c3eae7aa27"
TEST_SHA = "644cf132276de2179da515ea50f0e4dd4cae530d8cc042c76aec47878ad88132"
EVENT_MODEL_SHA = "cb391c53052fadfeb568132ac510b7784348867347bb6a7be802c6ad82e070ef"
OUT = ROOT / "delivery/continuity-edition/evidence"
BUDGETS = (1, 5, 10, 25, 50)
SITE = "lanl"
START, END = 1814400, 2592000
CHANNELS = (*study.CHANNELS, "source_user")


def digest(value):
    return hashlib.sha256(value).hexdigest()


def read_inputs(archive, model_receipt):
    if study.sha(archive) != ARCHIVE_SHA:
        raise ValueError("Unexpected portable input archive")
    if study.sha(model_receipt) != EVENT_MODEL_SHA:
        raise ValueError("Unexpected upstream model receipt")
    training_hashes = json.loads(model_receipt.read_bytes())["input_sha256"]["lanl"]
    chronology = {}
    with zipfile.ZipFile(archive) as z:
        manifest = json.loads(z.read("dataset/manifest.json"))
        for split, expected in {**training_hashes, "test": TEST_SHA}.items():
            raw = z.read(f"dataset/{split}.parquet")
            if digest(raw) != expected:
                raise ValueError(f"Changed {split} partition")
            times = pl.read_parquet(io.BytesIO(raw), columns=["timestamp"])["timestamp"]
            chronology[split] = [times.min(), times.max(), len(times)]
        test = z.read("dataset/test.parquet")
    if chronology != {"train": [3, 1209587, 100598], "validation": [1209602, 1814398, 100052],
                      "test": [1814402, 2591999, 250050]}:
        raise ValueError("Unexpected partition chronology")
    telemetry = pl.read_parquet(io.BytesIO(test), columns=list(CHANNELS))
    if telemetry["event_id"].n_unique() != len(telemetry):
        raise ValueError("Raw event IDs must be unique")
    return telemetry, chronology, manifest


def fallback_queue(ordered, graph_queue, candidate_terminals):
    """Fixed 4+1 and event-only queues; ordered sign-ins are history-scored, label-free."""
    prefix = [r["terminal"] for r in graph_queue if r["rank"] <= 4]
    missing = [(eid,score) for eid,score in ordered if eid not in candidate_terminals and eid not in prefix]
    mixed = [("two_hop", eid) for eid in prefix] + [("standalone", eid) for eid,_ in missing[:1]]
    return {"continuity_four_history_one": mixed, "history_events_five": [("standalone", eid) for eid,_ in ordered[:5]]}


def shift_prediction(raw, shift, heads, models, vocab, scratch, ledger):
    from scripts import continuity_model as cm
    rows = raw.with_columns(pl.col("event_id").cast(pl.String)).to_dicts()
    edges, paths, matrices, _ = cm.prepare(rows, SITE, c.Policy(beam=32, max_hops=2), models, vocab)
    logits = cm.score_heads(heads, matrices)
    logits["rarity"] = np.minimum(matrices["history"][:, 1], matrices["history"][:, 2])
    raw_ids = {study.atomic_id(SITE, r["event_id"]): int(r["event_id"]) for r in rows}
    ids = np.array([raw_ids[e.event_id] for e in edges], dtype=np.int64)
    pairs = np.asarray([p.indices for p in paths], dtype=int).reshape(-1, 2)
    terminals = ids[pairs[:, 1]]
    pl.DataFrame({"first": ids[pairs[:, 0]], "terminal": terminals}).write_parquet(scratch / f"{shift}_pairs.parquet")
    # Keep max score per candidate-available terminal before route deduplication.
    terminal_scores = pl.DataFrame({"event_id": terminals, **logits}).group_by("event_id").max().sort("event_id")
    terminal_scores.write_parquet(scratch / f"{shift}.parquet")
    pl.DataFrame({"event_id": ids[pairs[:, 0]], **logits}).group_by("event_id").max().sort("event_id").write_parquet(
        scratch / f"{shift}_first.parquet")
    ledger.update(np.array([shift], dtype="<i8").tobytes())
    for path in paths:
        ledger.update(bytes.fromhex(path.candidate_id))
    for name, scores in logits.items():
        ledger.update(name.encode() + np.asarray(scores, dtype="<f8").tobytes())
    queues = []
    for arm, scores in logits.items():
        ranking = c.rank_candidates(edges, paths, scores, [shift], max(BUDGETS))
        indices = np.asarray([row.path.indices for row in ranking.ranked], dtype=int).reshape(-1, 2)
        representatives = pl.DataFrame({"first": ids[indices[:, 0]], "terminal": ids[indices[:, 1]]})
        representatives.write_parquet(scratch / f"{shift}_{arm}_representatives.parquet")
        for row in ranking.ranked[:max(BUDGETS)]:
            i, j = row.path.indices
            queues.append(dict(arm=arm, rank=row.rank, score=row.score, candidate_id=row.path.candidate_id,
                               first=int(ids[i]), terminal=int(ids[j])))
    ledger.update(json.dumps(queues, sort_keys=True).encode())
    telem = pl.DataFrame([dict(event_id=e.event_id, timestamp=e.observed_at, source_host=e.source,
        destination_host=e.target, success=e.kind=="auth_success") for e in edges])
    lookup = {study.atomic_id(SITE,r["event_id"]):r for r in rows}
    telem = telem.with_columns(*[pl.Series(k,[lookup[e.event_id][k] for e in edges])
                                for k in ("authentication_type","logon_type")])
    enc = fit.n.encode(telem.select(fit.n.FIELDS),vocab)
    score = models["history_xgb"].predict_proba(fit.study.tree_inputs(enc,np.arange(len(edges)),True))[:,1]
    eligible = sorted((i for i,e in enumerate(edges) if e.eligible),key=lambda i:(-float(score[i]),edges[i].event_id))
    ordered = [(int(ids[i]),float(score[i])) for i in eligible]
    modes = fallback_queue(ordered, [r for r in queues if r["arm"]=="continuity"], set(terminals))
    (scratch/f"{shift}_fallback.json").write_text(json.dumps(modes),encoding="utf-8")
    return dict(shift_start=shift, events=len(raw), candidates=len(paths),
                ranked_routes=len(ranking.ranked), available_terminals=len(terminal_scores)), queues


def reviewed_hits(queue, tagged, budget):
    selected = [r for r in queue if r["rank"] <= budget]
    return len(selected), len({r["terminal"] for r in selected} & tagged)


def evaluate(telemetry, tagged, predictions, scratch, out):
    arms = list(dict.fromkeys(r["arm"] for _, q in predictions for r in q))
    rows, cases, scores, audit = [], [], [], []
    sensitivity, first_scores, fallback = [], [], []
    for meta, queues in predictions:
        shift = meta["shift_start"]
        partition = telemetry.filter(pl.col("timestamp").is_between(shift, shift+c.SHIFT, closed="left"))
        members = set(partition["event_id"].to_list()) & tagged
        fallback_path = scratch/f"{shift}_fallback.json"
        if fallback_path.exists():
            for mode, reviews in json.loads(fallback_path.read_bytes()).items():
                first = [eid for kind,eid in reviews if kind=="two_hop"]
                single = [eid for kind,eid in reviews if kind=="standalone"]
                fallback.append(dict(mode=mode, budget=5, shifts=1, tagged_events=len(members),two_hop_reviews=len(first),
                    single_reviews=len(single), reviews=len(reviews), distinct_tagged_hits=len((set(first)|set(single)) & members),
                    tagged_two_hop_terminal_hits=len(set(first)&members), tagged_standalone_hits=len(set(single)&members)))
        maximum = pl.read_parquet(scratch / f"{shift}.parquet")
        pair_frame = pl.read_parquet(scratch / f"{shift}_pairs.parquet")
        tagged_list = sorted(members)
        first_path = scratch / f"{shift}_first.parquet"
        if first_path.exists():
            first_scores.append(pl.read_parquet(first_path))
        first_tags = set(pair_frame["first"].to_list()) & members
        both_generated = pair_frame.filter(pl.col("first").is_in(tagged_list) & pl.col("terminal").is_in(tagged_list)).height
        available = set(maximum["event_id"].to_list()) & members
        if {"success","source_host","destination_host"} <= set(partition.columns):
            tagged_first = set(pair_frame["first"].to_list()) & members
            for event in partition.filter(pl.col("event_id").is_in(tagged_list)).to_dicts():
                eligible = bool(event["success"] and event["source_host"] != event["destination_host"])
                prior = partition.filter(pl.col("success") & (pl.col("source_host") != pl.col("destination_host")) &
                    (pl.col("destination_host") == event["source_host"]) & (pl.col("timestamp") < event["timestamp"]))
                noncycle = prior.filter(pl.col("source_host") != event["destination_host"])
                generated = event["event_id"] in available
                if generated != (eligible and len(noncycle) > 0):
                    raise ValueError("Tagged-terminal eligibility audit disagrees with candidate inventory")
                audit.append(dict(shift_start=shift, event_id=event["event_id"], timestamp=event["timestamp"],
                    success=event["success"], self_loop=event["source_host"] == event["destination_host"],
                    eligible_terminal=eligible, incoming_eligible_before=len(prior), noncycle_predecessors=len(noncycle),
                    generated_terminal=generated, appeared_as_first=event["event_id"] in tagged_first))
        scores.append(maximum)
        sample = [r for r in queues if r["rank"] <= 5]
        shown = {r[k] for r in sample for k in ("first", "terminal")}
        details = {r["event_id"]: dict(r, annotation="publisher-tagged" if r["event_id"] in members else "unlabeled")
                   for r in partition.filter(pl.col("event_id").is_in(list(shown))).to_dicts()}
        for r in sample:
            cases.append(dict(r, shift_start=shift, first=details[r["first"]], terminal=details[r["terminal"]]))
        for arm in arms:
            queue = [r for r in queues if r["arm"] == arm]
            rep_path = scratch / f"{shift}_{arm}_representatives.parquet"
            if rep_path.exists():
                representatives = pl.read_parquet(rep_path)
                rep_first = set(representatives["first"].to_list()) & members
                rep_last = set(representatives["terminal"].to_list()) & members
            for budget in BUDGETS:
                if rep_path.exists():
                    selected = [r for r in queue if r["rank"] <= budget]
                    hit_first = {r["first"] for r in selected} & members
                    hit_last = {r["terminal"] for r in selected} & members
                    sensitivity.append(dict(arm=arm,budget=budget,tagged_events=len(members),
                        before_dedup_first=len(first_tags),before_dedup_terminal=len(available),
                        before_dedup_either=len(first_tags | available),before_dedup_both_positions=len(first_tags & available),
                        after_dedup_first=len(rep_first),after_dedup_terminal=len(rep_last),
                        after_dedup_either=len(rep_first | rep_last),reviewed_first=len(hit_first),
                        reviewed_terminal=len(hit_last),reviewed_either=len(hit_first | hit_last)))

                reviews, hits = reviewed_hits(queue, members, budget)
                rows.append(dict(**meta, arm=arm, budget=budget, tagged_terminals=len(members),
                                 both_tagged_generated=both_generated, both_tagged_reviews=sum(
                                     r["first"] in members and r["terminal"] in members for r in queue if r["rank"] <= budget),
                                 available_tagged_terminals=len(available), reviews=reviews, distinct_tagged_hits=hits))
    if fallback:
        pl.DataFrame(fallback).group_by("mode","budget").agg(pl.exclude("mode","budget").sum()).sort("mode").write_csv(out/"lanl_fallback.csv")
    if sensitivity:
        pooled_first = pl.concat(first_scores)
        target_first = np.isin(pooled_first["event_id"].to_numpy(), sorted(tagged))
        first_ap = pl.DataFrame([dict(arm=arm,first_candidate_available_events=len(pooled_first),
            first_available_tag_proxy_ap=float(average_precision_score(target_first, pooled_first[arm].to_numpy()))
            if target_first.any() else None) for arm in arms])
        pl.DataFrame(sensitivity).group_by("arm","budget").agg(pl.exclude("arm","budget").sum()).join(
            first_ap,on="arm").with_columns(pl.lit("Post-hoc first/either endpoint sensitivity; same pre-annotation scored leads.").alias("scope")
            ).sort("arm","budget").write_csv(out / "lanl_first_endpoint_sensitivity.csv")
    if audit:
        pl.DataFrame(audit).sort("timestamp","event_id").write_csv(out / "lanl_tag_coverage.csv")
    table = pl.DataFrame(rows)
    table.write_csv(out / "lanl_shifts.csv")
    agg = table.group_by("arm","budget").agg(pl.len().alias("shifts"), pl.exclude("arm","budget","shift_start").sum())
    agg = agg.with_columns((pl.col("distinct_tagged_hits")/pl.col("tagged_terminals")).alias("recall_all"),
                           pl.when(pl.col("available_tagged_terminals")>0).then(pl.col("distinct_tagged_hits")/pl.col("available_tagged_terminals")).alias("recall_available"))
    agg.sort("arm","budget").write_csv(out / "lanl_summary.csv")
    pooled = pl.concat(scores)
    targets = np.isin(pooled["event_id"].to_numpy(), sorted(tagged))
    aps = [{"arm": arm, "available_terminals": len(pooled), "tagged_available": int(targets.sum()),
            "tagged_event_proxy_ap": float(average_precision_score(targets, pooled[arm].to_numpy())) if targets.any() else None} for arm in arms]
    pl.DataFrame(aps).write_csv(out / "lanl_terminal_ap.csv")
    (out/"lanl_cases.json").write_text(json.dumps(dict(selection="First five distinct ranked routes per arm in every shift, chosen before annotation.",
        source="LANL portable-flow-inputs.zip dataset/test.parquet; raw event IDs and anonymized host/account strings.",
        cases=cases), separators=(",",":")), encoding="utf-8")
    return table


def run(out=OUT, archive=ARCHIVE, model_dir=None):
    from scripts import continuity_model as cm
    out.mkdir(parents=True, exist_ok=True)
    bundle = fit.OUT / "multi_source"
    torch.set_num_threads(2)
    telemetry, chronology, manifest = read_inputs(archive, bundle/"receipt.json")
    heads = cm.load_heads(model_dir) if model_dir is not None else cm.load_heads()
    models, vocab, _ = fit.restore(bundle)
    ledger = hashlib.sha256()
    predictions = []
    with TemporaryDirectory() as tmp:
        scratch = Path(tmp)
        for shift in range(START, END, c.SHIFT):
            part = telemetry.filter(pl.col("timestamp").is_between(shift, shift+c.SHIFT, closed="left"))
            predictions.append(shift_prediction(part, shift, heads, models, vocab, scratch, ledger))
            print(f"Sealed shift {shift} with {predictions[-1][0]['candidates']} candidates", flush=True)
        fallback_ledger = hashlib.sha256()
        for shift in range(START,END,c.SHIFT):
            fallback_ledger.update((scratch/f"{shift}_fallback.json").read_bytes())
        fallback_seal = fallback_ledger.hexdigest()
        seal = ledger.hexdigest()
        (out/"lanl_prediction_seal.json").write_text(json.dumps({"sha256":seal,"fallback_sha256":fallback_seal,"shifts":len(predictions)}),encoding="utf-8")
        # First explicit read of reference column, after the global prediction seal is persisted.
        with zipfile.ZipFile(archive) as z:
            labels = pl.read_parquet(io.BytesIO(z.read("dataset/test.parquet")),columns=["event_id","label"])
        tagged = set(labels.filter(pl.col("label")==1)["event_id"].to_list())
        if len(tagged) != manifest["positive_counts"]["test"]:
            raise ValueError("Published join count mismatch")
        shifts = evaluate(telemetry, tagged, predictions, scratch, out)
    per_shift = shifts.unique("shift_start")
    receipt = dict(archive=str(archive.name),archive_sha256=ARCHIVE_SHA,test_member_sha256=TEST_SHA,
        event_models_sha256=EVENT_MODEL_SHA,chronology_min_max_count=chronology,manifest=manifest,
        path_model_receipt_sha256=study.sha(Path(model_dir or cm.MODEL_DIR)/"receipt.json"),
        fallback_policy="Exploratory follow-up fixed after primary coverage diagnosis: first four continuity routes plus one absent-as-terminal successful nonself event ranked by frozen history event score. Control: five successful nonself history-ranked events. Ties by site-hashed stable event ID. Independent label-free queues sealed before evaluation.",
        fallback_predictions_sha256=fallback_seal,predictions_sha256=seal, shift_count=len(predictions), min_sampled_unlabeled_events_per_shift=int(
            (per_shift["events"]-per_shift["tagged_terminals"]).min()),
        policy="Independent cold-start eight-hour shifts. Up to 32 eligible earlier events per terminal. No pre-shift input. One lead per ordered host route per arm and shift.",
        interpretation="Previously examined, min-hash enriched LANL sample across complete partition, with unsampled background omitted. Published event tags provide terminal retrieval only. Unlabeled rows have unknown status. No causal route truth.",
        terminal_ap="Pooled candidate-available event IDs only. Max candidate score before route deduplication; untagged treated as zero solely for tag retrieval. This is not attack-path precision.",
        artifacts={p.name:study.sha(p) for p in sorted(out.glob("lanl_*")) if p.name != "lanl_receipt.json"})
    (out/"lanl_receipt.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,default=OUT)
    parser.add_argument("--archive",type=Path,default=ARCHIVE)
    parser.add_argument("--model-dir",type=Path)
    args = parser.parse_args()
    run(args.out,args.archive,args.model_dir)

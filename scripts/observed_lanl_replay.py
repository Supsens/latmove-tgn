"""Score frozen rankers on the prespecified LANL 30-second prefixes, then join terminal tags."""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path

import numpy as np
import polars as pl

from scripts import observed_auth_replay as study
from scripts import observed_lanl_coverage as coverage
from scripts import observed_path_fit as fit


ARMS = ("native", "calibrated")
SITE = "lanl"
QUEUE_FIELDS = ("bucket_start", "arm", "rank", "candidate_id", "first_event_id", "terminal_event_id",
                "source_host", "relay_host", "destination_host", "model_score")
OUT = coverage.OUT
CACHE = coverage.ROOT/".build/observed-lanl-shifts"


def register(times):
    windows = {}
    for second in times:
        start = second // 30 * 30
        windows[start] = max(windows.get(start, start), second)
    return dict(sorted(windows.items()))


def score_window(start, logs, frozen, fitted):
    """No tag IDs, labels, or receipt fields enter either ranker."""
    raw = logs.select(coverage.FIELDS).sort("event_id").to_dicts()
    lookup = {study.cm.original.atomic_id(SITE, str(r["event_id"])): r for r in raw}
    if len(raw) != len(lookup) or not raw:
        raise ValueError("Expected nonempty unique source event IDs in bucket")
    edges, paths, matrices, _ = study.cm.prepare_with_scorer(
        raw, SITE, study.c.Policy(beam=32,max_hops=2), frozen.event_scores)
    scores = frozen.trees["continuity"].predict(matrices["continuity"])
    observed = [dict(event_id=r["event_id"], timestamp_ns=r["timestamp"]*study.NS,
                     source_host=r["source_host"], destination_host=r["destination_host"],
                     principal=r["source_user"], outcome="success" if r["success"] else "failure") for r in raw]
    proposals = []
    for path, score in zip(paths, scores, strict=True):
        a,b = (lookup[edges[i].event_id] for i in path.indices)
        users = [study.cm.account(r["source_user"]) for r in (a,b)]
        proposals.append(dict(candidate_id=path.candidate_id, first_event_id=a["event_id"],
            terminal_event_id=b["event_id"], frozen_score=float(score),
            account_equal=int(users[0] is not None and users[0] == users[1])))
    predictions = fit.probabilities(fit.features(observed, proposals), fitted)
    for row,prob in zip(proposals, predictions, strict=True):
        row["model_score"] = float(prob)
    queues, representatives = [], {}
    shift = start//study.c.SHIFT*study.c.SHIFT
    for arm, values in (("native",scores), ("calibrated",predictions)):
        ranked = study.c.rank_candidates(edges, paths, values, [shift], 5).ranked
        representatives[arm] = [lookup[edges[r.path.indices[1]].event_id]["event_id"] for r in ranked]
        for r in ranked[:5]:
            a,b = (lookup[edges[i].event_id]["event_id"] for i in r.path.indices)
            queues.append(dict(bucket_start=start, arm=arm, rank=r.rank, candidate_id=r.path.candidate_id,
                first_event_id=a, terminal_event_id=b, source_host=r.path.hosts[0], relay_host=r.path.hosts[1],
                destination_host=r.path.hosts[2], model_score=r.score))
    return proposals, queues, representatives


def seal_rankings(cache, out):
    audit = json.loads((out/"summary.json").read_bytes())
    if (coverage.sha(coverage.TAGS) != coverage.TAG_SHA or audit["raw_sha256"] != coverage.RAW_SHA
            or audit["sample_test_member_sha256"] != coverage.TEST_SHA or audit["raw_reconciled_terminals"] != 50
            or study.sha(fit.MODEL) != fit.MODEL_SHA):
        raise ValueError("Required reconciled dense source and frozen models")
    windows = register(pl.read_csv(coverage.TAGS, columns=["timestamp"])["timestamp"])
    frozen = study.replay.FrozenModel()
    fitted = json.loads(fit.MODEL.read_bytes())
    sealed = out/"replay_receipt.json"
    if sealed.exists():
        raise ValueError("Rankings are already sealed")
    queues, entries, output = [], [], {}
    ledger = hashlib.sha256()
    groups = defaultdict(list)
    for start,end in windows.items():
        groups[start//study.c.SHIFT*study.c.SHIFT].append((start,end))
    for shift, intervals in sorted(groups.items()):
        files = list(cache.glob(f"{shift}-*.parquet"))
        if not files:
            raise ValueError(f"Missing dense source fragments for {shift}")
        scan = pl.scan_parquet(files).select(coverage.FIELDS)
        for start,end in intervals:
            logs = scan.filter(pl.col("timestamp").is_between(start,end)).collect().sort("event_id")
            proposals, selected, reps = score_window(start, logs, frozen, fitted)
            for r in proposals:
                ledger.update(json.dumps(r, separators=(",",":"), sort_keys=True).encode()+b"\n")
            queues.extend(selected)
            # Store complete stage memberships as source event IDs for later independent tag join.
            output[str(start)] = dict(events=logs["event_id"].to_list(),
                generated=sorted({p["terminal_event_id"] for p in proposals}),
                representatives={arm:sorted(set(ids)) for arm,ids in reps.items()})
            entries.append(dict(bucket_start=start, last_second=end, events=len(logs), candidates=len(proposals),
                                routes=len(reps["native"])))
    study.write_csv(out/"replay_queues.csv", QUEUE_FIELDS, queues)
    study.write_json(out/"replay_memberships.json", output)
    study.write_json(sealed, dict(windows=entries, raw_sha256=coverage.RAW_SHA,
        candidates_scores_sha256=ledger.hexdigest(), queues_sha256=study.sha(out/"replay_queues.csv"),
        memberships_sha256=study.sha(out/"replay_memberships.json"), tree_sha256=study.replay.TREE_SHA,
        fitted_sha256=fit.MODEL_SHA, coverage_receipt_sha256=study.sha(out/"summary.json")))


def evaluate(out):
    receipt = json.loads((out/"replay_receipt.json").read_bytes())
    for fil,key in (("replay_queues.csv","queues_sha256"),("replay_memberships.json","memberships_sha256"),
                    ("summary.json","coverage_receipt_sha256")):
        if study.sha(out/fil) != receipt[key]:
            raise ValueError("Sealed ranking evidence changed")
    if coverage.sha(coverage.TAGS) != coverage.TAG_SHA:
        raise ValueError("Tagged cohort changed")
    refs = defaultdict(set)
    for r in pl.read_csv(coverage.TAGS).iter_rows(named=True):
        refs[r["timestamp"]//30*30].add(r["event_id"])
    queues = defaultdict(list)
    for r in study.read_csv(out/"replay_queues.csv"):
        queues[int(r["bucket_start"]), r["arm"]].append(int(r["terminal_event_id"]))
    stage = json.loads((out/"replay_memberships.json").read_bytes())
    rows = []
    for w in receipt["windows"]:
        start = w["bucket_start"]
        member, tagged = stage[str(start)], refs[start]
        if not tagged.issubset(member["events"]):
            raise ValueError("Registered tags missing from dense window")
        for arm in ARMS:
            reviewed = queues[start,arm]
            rows.append(dict(**w,arm=arm,tagged_terminals=len(tagged),reviews=len(reviewed),
                generated_tagged=len(tagged.intersection(member["generated"])),
                represented_tagged=len(tagged.intersection(member["representatives"][arm])),
                reviewed_tagged=len(tagged.intersection(reviewed))))
    study.write_csv(out/"replay_windows.csv",rows[0],rows)
    windows = receipt["windows"]
    result = dict(windows=len(windows), events=sum(w["events"] for w in windows),
        candidates=sum(w["candidates"] for w in windows), tagged_terminals=sum(map(len,refs.values())),
        arms={arm:{k:sum(r[k] for r in rows if r["arm"]==arm) for k in (
            "generated_tagged","represented_tagged","reviewed_tagged","reviews","routes")} for arm in ARMS},
        exact_path_references=None, score_receipt_sha256=study.sha(out/"replay_receipt.json"),
        interpretation="Tag-selected dense prefixes with cold state. Distinct tagged terminal retrieval; causal predecessor unknown.")
    for arm in ARMS:
        counts = result["arms"][arm]
        for k in ("generated", "represented", "reviewed"):
            counts[k + "_tagged_terminals"] = counts[k + "_tagged"]
    study.write_json(out/"replay_summary.json", result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("score","evaluate"))
    parser.add_argument("--cache", type=Path, default=CACHE)
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    if args.mode == "score":
        seal_rankings(args.cache, args.out)
    else:
        print(json.dumps(evaluate(args.out), indent=2))


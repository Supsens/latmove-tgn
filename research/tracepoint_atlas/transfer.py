"""Offline, retrospective application to two archived RPC prefixes."""

import json
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

from evidence import HERE, ROOT, check, hashed, pair, route
from models import BUDGETS, rank
from ties import limits, summarize

DATA = ROOT / "research/journal_external"
sys.path.insert(0, str(DATA))
import alibaba_followup as later  # noqa: E402
import alibaba_rpc as rpc  # noqa: E402

REPORTS = {
    "0": ("alibaba_rpc.json", "279dd1f901f71987f3accc68e8e183170fc397987f8b5e44c03ce0e63352947d"),
    "12": (
        "alibaba_followup.json",
        "e30dc946b439d7bdca463d0d9b4ff919d1da6ddee3e0fa3af58f6ceab2300467",
    ),
}


def ledger(path, read, archived):
    by_block, rows = defaultdict(list), defaultdict(list)
    sealed = defaultdict(lambda: defaultdict(list))
    with tempfile.TemporaryDirectory(dir=HERE) as tmp:
        work = Path(tmp)
        observed = work / "observed.jsonl"
        # Reproduce Windows line endings for the passive inventory on other platforms.
        with observed.open("w", encoding="utf8", newline="\r\n") as f:
            for raw in read(path):
                event = rpc.observation(raw)
                if event:
                    by_block[event["block_id"]].append(event)
                    f.write(json.dumps(event) + "\n")
        scores = work / "scores"
        rpc.replay.score(observed, scores, calibrated=True)
        seal = json.loads((scores / "seal.json").read_bytes())
        check(seal == archived["model_seal"], "RPC replay differs from archived scores")
        for r in rpc.replay.read_csv(scores / "candidates.csv"):
            b = int(r["block_id"])
            if r["arm"] == "native":
                rows[b].append(r)
            if r["arm"] == "calibrated":
                sealed[b]["fitted_scores"].append(float(r["model_score"]))
        for r in rpc.replay.read_csv(scores / "queues.csv"):
            if r["arm"] in ("native", "calibrated"):
                arm = "native" if r["arm"] == "native" else "fitted"
                sealed[int(r["block_id"])][arm].append(r["candidate_id"])
    return by_block, rows, sealed


def evaluate_rpc(published, local, lookup):
    original = DATA / "alibaba_first_mib.bin"
    followup = DATA / "alibaba_12_first_mib.bin"
    prior = {r["traceid"] for r in rpc.rows(original)}

    def disjoint(path):
        for row in rpc.rows(path, later.SHA, "MSCallGraph_12.csv"):
            check(row["traceid"] not in prior, "Trace overlap across archived prefixes")
            row[""] = "MSCallGraph_12.csv:" + row[""]
            yield row

    totals = defaultdict(Counter)
    sensitivity = defaultdict(Counter)
    per_block = []
    for shard, path, read in (("0", original, rpc.rows), ("12", followup, disjoint)):
        report_name, digest = REPORTS[shard]
        archived = json.loads(hashed((DATA / report_name).read_bytes(), digest))
        events, groups, sealed = ledger(path, read, archived)
        rankings = {
            b: rank(events[b], rows, published, local, lookup, sealed[b])
            for b, rows in groups.items()
        }
        counts, truth, keys = rpc.reference(path, read)
        check(counts == archived["reference_counts"], "Parentage inventory mismatch")
        check(sum(map(len, groups.values())) == archived["unique_proposals"], "Proposal mismatch")
        indices = {e["event_id"]: b for b, group in events.items() for e in group}
        refs = Counter(indices[p] for p, _ in truth)
        for b, rows in sorted(groups.items()):
            exact, ambiguous = set(), set()
            for i, r in enumerate(rows):
                p, c = pair(r)
                (pt, pr), (ct, cr) = keys[p], keys[c]
                if (p, c) in truth:
                    exact.add(i)
                elif pt == ct and "." in cr and pr == cr.rsplit(".", 1)[0]:
                    ambiguous.add(i)
            check(len(exact) == refs[b], "Eligible RPC links missed by proposal")
            scores, queues = rankings[b]
            for (arm, cap), queue in queues.items():
                if cap == 0:
                    bounds = limits(rows, queue, scores[arm], exact)
                    sensitivity["rpc-" + shard, arm].update(bounds)
                represented = len(exact.intersection(queue))
                for k in BUDGETS:
                    top = queue[:k]
                    metrics = dict(
                        refs=refs[b],
                        candidates=len(rows),
                        generated=len(exact),
                        represented=represented,
                        reviews=len(top),
                        hits=len(exact.intersection(top)),
                        ambiguous=len(ambiguous.intersection(top)),
                        routes=len({route(rows[i]) for i in top}),
                    )
                    totals[shard, arm, cap, k].update(metrics)
                    per_block.append(dict(shard=shard, block=b, arm=arm, cap=cap, k=k, **metrics))
        for arm, old in (("fitted", "calibrated"), ("native", "native"), ("gap", "shortest_gap")):
            expected = archived["review"][old]
            actual = totals[shard, arm, 1, 5]
            check(
                actual["hits"] == expected["hits"]
                and actual["reviews"] == expected["reviews"]
                and actual["ambiguous"] == expected["ambiguous_same_parent_keys"],
                "Published RPC workload could not be reproduced",
            )
    result = [
        dict(shard=s, arm=a, cap=c, k=k, **metrics) for (s, a, c, k), metrics in totals.items()
    ]
    return result, per_block, summarize(sensitivity)

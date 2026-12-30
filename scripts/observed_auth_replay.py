"""Replay passive authentication records, then evaluate separately sealed queues."""
import argparse
import csv
import hashlib
import json
from shutil import copyfileobj
from tempfile import TemporaryDirectory
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import polars as pl

from latmove_tgn.phase3 import candidates as c
from scripts import continuity_model as cm
from scripts import continuity_replay as replay

NS = 1_000_000_000
SITE = "observed-auth"
ARMS = ("legacy", "native", "agreement")
BUDGETS = (1, 5, 10)
FIELDS = {"event_id", "block_id", "timestamp_ns", "source_host", "destination_host",
          "principal", "outcome", "authentication_type"}
COLUMNS = ("block_id", "arm", "candidate_id", "first_event_id", "terminal_event_id",
           "source_host", "relay_host", "destination_host", "gap_ns", "account_equal", "frozen_score")


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read_jsonl(path):
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            if line.strip():
                yield json.loads(line)


def bounded_observations(path):
    total = 0
    with path.open("rb") as stream:
        while line := stream.readline(replay.MAX_LINE + 1):
            total += len(line)
            if len(line) > replay.MAX_LINE or total > replay.MAX_BYTES:
                raise ValueError("Replay exceeds line or total byte limit")
            if line.strip():
                yield json.loads(line)


def inputs(path):
    groups, seen = defaultdict(list), set()
    for row in bounded_observations(path):
        if not isinstance(row, dict) or set(row) != FIELDS:
            raise ValueError("Expected only registered passive authentication fields")
        if type(row["block_id"]) is not int or row["block_id"] < 0:
            raise ValueError("Expected nonnegative integer block_id")
        for key in ("event_id", "source_host", "destination_host", "authentication_type"):
            replay.checked_string(row[key], key)
        if type(row["timestamp_ns"]) is not int or not 0 <= row["timestamp_ns"] < 2**63:
            raise ValueError("Expected a nonnegative int64 timestamp_ns")
        if row["principal"] is not None and (not isinstance(row["principal"], str) or len(row["principal"]) > 256):
            raise ValueError("Expected string or null principal")
        if row["outcome"] not in ("success", "failure"):
            raise ValueError("Expected success or failure")
        if row["event_id"] in seen:
            raise ValueError("Repeated event ID")
        seen.add(row["event_id"])
        group = groups[row["block_id"]]
        group.append(row)
        if len(seen) > replay.MAX_EVENTS or len(groups) > replay.MAX_SHIFTS or len(group) > replay.MAX_SHIFT_EVENTS:
            raise ValueError("Replay exceeds event or block limits")
    if not seen:
        raise ValueError("Empty observations")
    return groups


def normalize(row, scale):
    return dict(event_id=row["event_id"], timestamp=row["timestamp_ns"] // scale,
                source_host=row["source_host"], destination_host=row["destination_host"],
                source_user=row["principal"], authentication_type=row["authentication_type"],
                logon_type="Unknown", success=row["outcome"] == "success")


def native_event_scores(model, frame):
    net = replay.network
    enc = net.encode(frame.select(net.FIELDS), model.vocab)
    # encode indexes context using integer nanoseconds. gather expects its ages in seconds.
    enc.time = (enc.time - enc.time[0]).astype(np.float64) / NS
    ids = np.arange(len(frame))
    graph = np.mean([net.predict(head, enc, ids) for head in model.nets], axis=0)
    history = []
    for start in range(0, len(ids), 2048):
        x, msg, mask = enc.gather(ids[start:start+2048])
        features = np.concatenate((x, (msg.sum(2)/net.K).reshape(len(x), -1),
                                   mask.mean(2).astype(np.float32)), axis=1)
        history.append(model.trees["event"].predict(features))
    return np.concatenate(history), graph


def native_prepare(rows, model):
    data = sorted(rows, key=lambda r: (r["timestamp"], cm.original.atomic_id(SITE, r["event_id"])))
    edges = [c.Edge(SITE, cm.original.atomic_id(SITE, r["event_id"]), r["source_host"],
                    r["destination_host"], r["timestamp"], r["timestamp"],
                    "auth_success" if r["success"] else "auth_failure") for r in data]
    paths = c.propose(edges, c.Policy(max_hops=2, max_gap=c.Policy().max_gap*NS)).paths
    hist, graph = native_event_scores(model, pl.DataFrame(data))
    # Shared features include comparisons whose time thresholds assume seconds.
    # Preserve exact integer comparisons for latest arrivals and repair dimensional terms.
    matrix = cm.aligned_matrices(edges, paths, data, c.rarity_scores(edges), hist, graph)["continuity"]
    users = [cm.account(r["source_user"]) for r in data]
    times = np.array([e.observed_at for e in edges], dtype=np.int64)
    prior = cm.prior_context(edges, users)
    recent = (prior >= 0) & ((times[:, None] - np.maximum(prior, 0)) <= cm.WINDOW*NS)
    a, b = np.asarray([p.indices for p in paths], dtype=int).reshape(-1, 2).T
    matrix[:, 0] = np.log1p((times[b]-times[a])/NS)
    matrix[:, -5:-3] = recent[a]
    matrix[:, -3:-1] = recent[b]
    matrix[:, -1] = matrix[:, cm.AGREEMENT.index("account_equal")].astype(bool) & recent[b, 0] & (prior[b, 0] == times[a])
    return edges, paths, matrix


def block_candidates(block, rows, model):
    raw = {cm.original.atomic_id(SITE, r["event_id"]): r for r in rows}
    for mode, scale in (("legacy", NS), ("native", 1)):
        data = [normalize(r, scale) for r in rows]
        replay.check_work(data)
        if mode == "legacy":
            edges, paths, matrices, _ = cm.prepare_with_scorer(
                data, SITE, c.Policy(beam=32, max_hops=2), model.event_scores)
            matrix = matrices["continuity"]
        else:
            edges, paths, matrix = native_prepare(data, model)
        scores = model.trees["continuity"].predict(matrix)
        for p, score in zip(paths, scores, strict=True):
            first, last = (raw[edges[i].event_id] for i in p.indices)
            u, v = (cm.account(r["principal"]) for r in (first, last))
            result = dict(block_id=block, candidate_id=p.candidate_id, first_event_id=first["event_id"],
                          terminal_event_id=last["event_id"], source_host=p.hosts[0], relay_host=p.hosts[1],
                          destination_host=p.hosts[2], gap_ns=last["timestamp_ns"]-first["timestamp_ns"],
                          account_equal=int(u is not None and u == v), frozen_score=float(score))
            yield dict(result, arm=mode)
            if mode == "native":
                yield dict(result, arm="agreement")


def rank_arm(rows, arm):
    def key(r):
        if arm == "shortest_gap":
            return r["gap_ns"], r["candidate_id"]
        head = (-r["model_score" if arm == "calibrated" else "frozen_score"], r["candidate_id"])
        return (-r["account_equal"], r["gap_ns"], *head) if arm == "agreement" else head
    seen = set()
    for r in sorted(rows, key=key):
        route = (r["source_host"], r["relay_host"], r["destination_host"])
        if route not in seen:
            seen.add(route)
            yield dict(r, rank=len(seen))


def write_csv(path, keys, rows):
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=keys)
        writer.writeheader()
        writer.writerows(rows)


def read_csv(path):
    with path.open(newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False)+"\n", encoding="utf-8")


def score(events, out, calibrated=False, shortest_gap=False):
    from scripts import observed_path_fit as fit
    arms = (*ARMS, "calibrated") if calibrated else ARMS
    if shortest_gap:
        arms = (*arms, "shortest_gap")
    fitted = None
    if calibrated:
        fitted = json.loads(fit.MODEL.read_bytes())
        if sha(fit.MODEL) != fit.MODEL_SHA:
            raise ValueError("Fitted model differs from the frozen release")
    groups = inputs(events)
    out.mkdir(exist_ok=True, parents=True)
    if any((out/name).exists() for name in ("seal.json", "candidates.csv", "queues.csv")):
        raise ValueError("Use a new scoring directory")
    model = replay.FrozenModel()
    candidates, queues = [], []
    for block, rows in sorted(groups.items()):
        by_arm = defaultdict(list)
        for candidate in block_candidates(block, rows, model):
            candidates.append(candidate)
            by_arm[candidate["arm"]].append(candidate)
        if calibrated:
            native = by_arm["native"]
            scores = fit.probabilities(fit.features(rows, native), fitted)
            by_arm["calibrated"] = [dict(r, arm="calibrated", model_score=float(s))
                                    for r,s in zip(native, scores, strict=True)]
            candidates.extend(by_arm["calibrated"])
        if shortest_gap:
            by_arm["shortest_gap"] = [dict(r, arm="shortest_gap") for r in by_arm["native"]]
            candidates.extend(by_arm["shortest_gap"])
        for arm in arms:
            queues.extend(rank_arm(by_arm[arm], arm))
    columns = (*COLUMNS, "model_score") if calibrated else COLUMNS
    with TemporaryDirectory(dir=out) as directory:
        staged = Path(directory)
        write_csv(staged/"candidates.csv", columns, candidates)
        write_csv(staged/"queues.csv", (*columns, "rank"), queues)
        write_json(staged/"seal.json", dict(format="observed-auth-v1", events_sha256=sha(events),
                   model_sha256=replay.TREE_SHA, candidates_sha256=sha(staged/"candidates.csv"),
                   queues_sha256=sha(staged/"queues.csv"), blocks={b:len(r) for b,r in sorted(groups.items())},
                   **(dict(arms=arms) if calibrated or shortest_gap else {}),
                   **(dict(calibrated_sha256=fit.MODEL_SHA) if calibrated else {})))
        publish_scores(staged, out)


def publish_scores(staged, out):
    # Exclusive creation prevents parallel scorers from replacing files. Seal is published last.
    published = []
    try:
        for name in ("candidates.csv", "queues.csv", "seal.json"):
            target = out/name
            with (staged/name).open("rb") as source, target.open("xb") as dest:
                published.append(target)
                copyfileobj(source, dest)
    except OSError:
        for target in reversed(published):
            target.unlink(missing_ok=True)
        raise


def evaluate(events, truth, out):
    seal = json.loads((out/"seal.json").read_bytes())
    arms = seal.get("arms", ARMS)
    for path, key in ((events, "events"), (out/"candidates.csv", "candidates"), (out/"queues.csv", "queues")):
        if sha(path) != seal[key+"_sha256"]:
            raise ValueError(f"Sealed {key} checksum differs")
    groups = inputs(events)
    refs = defaultdict(set)
    by_event = {r["event_id"]:r for rows in groups.values() for r in rows}
    if truth.is_dir():
        from scripts.observed_auth_capture import verify
        references = verify(truth)
        if sha(truth/"passive.jsonl") != seal["events_sha256"]:
            raise ValueError("Receipt capture does not match sealed observations")
    else:
        references = list(read_jsonl(truth))
    for r in references:
        pair = r["first_event_id"], r["second_event_id"]
        b = r["block_id"]
        if type(b) is not int or any(e not in by_event or by_event[e]["block_id"] != b for e in pair) or pair in refs[b]:
            raise ValueError("Invalid receipt pair or block")
        refs[b].add(pair)
    def index(name):
        result = defaultdict(dict)
        for row in read_csv(out/name):
            result[int(row["block_id"]), row["arm"]][row["first_event_id"], row["terminal_event_id"]] = row
        return result
    all_candidates, all_reps = index("candidates.csv"), index("queues.csv")
    blocks, cases = [], []
    identity = defaultdict(Counter)
    totals = defaultdict(Counter)
    for block in sorted(groups):
        for arm in arms:
            cand, reps = all_candidates[block,arm], all_reps[block,arm]
            targets = refs[block]
            for k in BUDGETS:
                selected = {p for p,r in reps.items() if int(r["rank"]) <= k}
                count = dict(events=len(groups[block]), references=len(targets), candidates=len(cand),
                    routes=len(reps), generated=len(targets & cand.keys()), represented=len(targets & reps.keys()),
                    reviews=len(selected), hits=len(targets & selected))
                blocks.append(dict(block_id=block, arm=arm, budget=k, **count))
                totals[arm,k].update(count)
                for pair in targets:
                    users = [cm.account(by_event[e]["principal"]) for e in pair]
                    kind = ("unknown" if None in users else "same" if users[0] == users[1] else "changed")
                    identity[arm,k,kind].update(references=1, generated=int(pair in cand),
                        represented=int(pair in reps), hits=int(pair in selected))
            for pair in sorted(targets):
                first, last = (by_event[e] for e in pair)
                rank = int(reps[pair]["rank"]) if pair in reps else None
                stage = ("not_generated" if pair not in cand else "route_dedup" if rank is None else
                         "below_budget" if rank > 5 else "reviewed")
                cases.append(dict(block_id=block, arm=arm, first_event_id=pair[0], terminal_event_id=pair[1],
                    first_principal=first["principal"], terminal_principal=last["principal"],
                    source_host=first["source_host"], relay_host=last["source_host"],
                    destination_host=last["destination_host"], gap_ns=last["timestamp_ns"]-first["timestamp_ns"],
                    rank=rank, stage_at_five=stage))
    comparison = [dict(arm=arm, budget=k, **totals[arm,k]) for arm in arms for k in BUDGETS]
    write_csv(out/"comparison.csv", comparison[0], comparison)
    write_csv(out/"blocks.csv", blocks[0], blocks)
    write_csv(out/"misses.csv", ("block_id","arm","first_event_id","terminal_event_id","first_principal",
        "terminal_principal","source_host","relay_host","destination_host","gap_ns","rank","stage_at_five"), cases)
    identity_rows = [dict(arm=a, budget=k, identity=kind, **counts)
                     for (a,k,kind),counts in sorted(identity.items())]
    write_csv(out/"identity.csv", ("arm","budget","identity","references","generated","represented","hits"), identity_rows)
    summary = dict(identity_at_five=[r for r in identity_rows if r["budget"]==5], block_count=len(groups), event_count=len(by_event), reference_count=sum(map(len,refs.values())),
                   seal_sha256=sha(out/"seal.json"), reference_pairs_sha256=c.stable_hash(sorted((b,*p) for b,pairs in refs.items() for p in pairs)), comparison=comparison,
                   blocks=[r for r in blocks if r["budget"]==5],
                   examples=[example for arm in arms for stage in ("not_generated","route_dedup","below_budget","reviewed")
                       for example in [next((r for r in cases if r["arm"]==arm and r["stage_at_five"]==stage), None)]
                       if example is not None])
    paired = []
    comparisons = [("legacy","native"), ("native","agreement"), ("legacy","agreement")]
    if "calibrated" in arms:
        comparisons.append(("native","calibrated"))
    if "shortest_gap" in arms:
        comparisons.append(("native", "shortest_gap"))
    for baseline, comparison_arm in comparisons:
        for k in BUDGETS:
            delta = []
            for b in sorted(groups):
                baseline_hits = {p for p,r in all_reps[b,baseline].items() if int(r["rank"])<=k} & refs[b]
                other_hits = {p for p,r in all_reps[b,comparison_arm].items() if int(r["rank"])<=k} & refs[b]
                delta.append((len(other_hits)-len(baseline_hits), len(baseline_hits & other_hits)))
            paired.append(dict(baseline=baseline, comparison=comparison_arm, budget=k,
                               blocks_won=sum(d>0 for d,_ in delta), blocks_tied=sum(d==0 for d,_ in delta),
                               blocks_lost=sum(d<0 for d,_ in delta), common_hits=sum(m for _,m in delta),
                               net_hits=sum(d for d,_ in delta)))
    write_csv(out/"paired.csv", paired[0], paired)
    summary["paired"] = paired
    summary["timing"] = dict(reference_pairs_tied_native=sum(by_event[a]["timestamp_ns"]==by_event[b]["timestamp_ns"]
        for targets in refs.values() for a,b in targets), reference_pairs_tied_seconds=sum(
        by_event[a]["timestamp_ns"]//NS==by_event[b]["timestamp_ns"]//NS for targets in refs.values() for a,b in targets),
        native_tied_event_groups=sum(sum(n>1 for n in Counter(r["timestamp_ns"] for r in rows).values()) for rows in groups.values()),
        elapsed_ns=max(r["timestamp_ns"] for r in by_event.values())-min(r["timestamp_ns"] for r in by_event.values()))
    write_json(out/"summary.json", summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    for mode in ("score","evaluate"):
        args = modes.add_parser(mode)
        args.add_argument("events", type=Path)
        if mode == "evaluate":
            args.add_argument("truth", type=Path)
        else:
            args.add_argument("--calibrated", action="store_true", help="Include the packaged fitted logistic model")
            args.add_argument("--shortest-gap", action="store_true", help="Include the retrospective shortest-gap comparator")
        args.add_argument("out", type=Path)
    args = parser.parse_args()
    if args.mode == "score":
        score(args.events, args.out, calibrated=args.calibrated, shortest_gap=args.shortest_gap)
    else:
        evaluate(args.events, args.truth, args.out)


if __name__ == "__main__":
    main()







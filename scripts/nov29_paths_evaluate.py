"""Join Phase 3 sealed candidate/review artefacts to existing archival references."""
from __future__ import annotations

import argparse
from collections import defaultdict
from pathlib import Path

from latmove_tgn.phase3 import candidates as c
from scripts import nov29_paths_predict as p

OUT = p.ROOT / "results_final_delivery/phase3_paths"
AGGREGATES = p.ROOT / "delivery/phase3/results/paths"
TRUTH_FILES = {
    "picodomain": "265d848a9ec62222800b93fcec01b3c99717d7d818e1b66b09c42249f29c5f9c",
    "picodomain_transport": "06277b39b0d7ff0dba30e888626bd22a0696ec7925b77161a2a2d803fc1c54df",
    "authchain_v2_control": "596dc29435e0fde2b50aab10cef3b65e1f5f1b1660774911ad0b553a69786ba6",
}


def _matching(refs_to_proposals):
    """Maximum one-to-one bipartite assignment, indexed by proposal identity."""
    owner = {}

    def visit(ref, visited):
        for proposal in refs_to_proposals[ref]:
            if proposal in visited:
                continue
            visited.add(proposal)
            if proposal not in owner or visit(owner[proposal], visited):
                owner[proposal] = ref
                return True
        return False

    for ref in sorted(refs_to_proposals):
        visit(ref, set())
    return set(owner.values())


def _ratio(n, d):
    return n / d if d else None


def _compatible(edge, hop):
    return (edge.eligible and (edge.source, edge.target) == (hop["source_host"], hop["destination_host"])
            and hop["start"] <= edge.observed_at <= hop["end"]
            and ("event_id" not in hop or edge.event_id == hop["event_id"]))


def beam_diagnostic(edges, ref, paths, policy):
    """Post-join audit of one route with one compatible terminal observation."""
    hops = ref["hops"]
    terminals = [i for i, edge in enumerate(edges) if _compatible(edge, hops[-1])]
    if len(terminals) != 1 or not 3 <= len(hops) <= policy.max_hops:
        raise ValueError("Diagnostic needs one compatible terminal and a 3+ hop in-bound reference")
    i = terminals[0]
    terminal = edges[i]
    prefixes = [q for q in paths if len(q.indices) == len(hops) - 1
                and all(_compatible(edges[index], hop) for index, hop in zip(q.indices, hops))]
    valid = [q for q in prefixes if c.ordered(edges[q.indices[-1]], terminal)
             and terminal.observed_at - edges[q.indices[-1]].observed_at <= policy.max_gap
             and terminal.target not in q.hosts]
    kept = [q for q in paths if len(q.indices) == len(hops) and q.indices[-1] == i]
    min_lead = (min(edges[q.indices[0]].observed_at for q in kept)
                - max(edges[q.indices[0]].observed_at for q in valid)) if kept and valid else None
    return dict(beam_per_terminal_and_length=policy.beam, reference_hops=len(hops),
                compatible_terminal_events=len(terminals), retained_compatible_proper_prefixes=len(prefixes),
                valid_extensions_at_terminal_event=len(valid),
                valid_extension_gap_seconds=sorted({terminal.observed_at - edges[q.indices[-1]].observed_at
                                                   for q in valid}),
                retained_at_terminal_event_and_length=len(kept),
                retained_compatible_exact_at_terminal_event=sum(
                    all(_compatible(edges[index], hop) for index, hop in zip(q.indices, hops)) for q in kept),
                retained_start_min_lead_seconds=min_lead)


def assess(edges, references, paths, ranked):
    """Assess path-level ceilings and review metrics only after the artefacts are sealed."""
    by_pair = defaultdict(list)
    for i, e in enumerate(edges):
        if e.eligible:
            by_pair[e.source, e.target].append(i)
    generated_by_first = defaultdict(list)
    for q in paths:
        generated_by_first[edges[q.indices[0]].source, edges[q.indices[0]].target].append(q)
    ranked_by_first = defaultdict(list)
    for r in ranked:
        e = edges[r.path.indices[0]]
        ranked_by_first[e.source, e.target].append(r)

    refs, hoprows, seen = [], [], set()
    summary = dict(documented_references=len(references), excluded_failed=0,
                   completed_references=0, first_hop_observable=0,
                   all_hops_observable=0, order_observable=0)
    stages = {s: {} for s in ("generated", "ranked", "reviewed", "first_start")}
    for ref in references:
        pid, hops = ref["path_id"], ref["hops"]
        if (pid in seen or len(hops) < 2 or any(h["start"] > h["end"] for h in hops)
                or any(a["destination_host"] != b["source_host"] for a, b in zip(hops, hops[1:]))):
            raise ValueError("Reference IDs must be unique; ordered hops must form a contiguous route")
        seen.add(pid)
        if any(h.get("success", True) is False for h in hops):
            summary["excluded_failed"] += 1
            continue
        matches = [{i for i in by_pair[h["source_host"], h["destination_host"]]
                    if _compatible(edges[i], h)} for h in hops]
        summary["completed_references"] += 1
        summary["first_hop_observable"] += bool(matches[0])
        summary["all_hops_observable"] += all(matches)
        # Compatibility under both clocks, no generator bounds or tie-breaker.
        reachable = matches[0]
        order_prefix = int(bool(reachable))
        for m in matches[1:]:
            if not reachable:
                break
            reachable = {i for i in m if any(c.ordered(edges[j], edges[i]) for j in reachable)}
            order_prefix += bool(reachable)
        summary["order_observable"] += order_prefix == len(hops)

        def prefix(path):
            n = 0
            for i, m in zip(path.indices, matches):
                if i not in m:
                    break
                n += 1
            return n

        pair = (hops[0]["source_host"], hops[0]["destination_host"])
        gen = [(q, prefix(q)) for q in generated_by_first[pair]]
        ranks = [(r, prefix(r.path)) for r in ranked_by_first[pair]]
        reviewed = [(r, n) for r, n in ranks if r.reviewed]
        full = lambda indices, count: len(indices) == count == len(hops)
        stages["generated"][pid] = [q.candidate_id for q, n in gen if full(q.indices, n)]
        stages["ranked"][pid] = [r.path.candidate_id for r, n in ranks if full(r.path.indices, n)]
        stages["reviewed"][pid] = [r.path.candidate_id for r, n in reviewed if full(r.path.indices, n)]
        stages["first_start"][pid] = [r.path.candidate_id for r, n in reviewed if n >= 1]
        best_exact_rank = min((r.rank for r, n in ranks if full(r.path.indices, n)), default=None)
        gen_prefix = max((n for _, n in gen), default=0)
        rank_prefix = max((n for _, n in ranks), default=0)
        review_prefix = max((n for _, n in reviewed), default=0)
        refs.append(dict(path_id=pid, length=len(hops), order_prefix=order_prefix,
                         generated_prefix=gen_prefix, ranked_prefix=rank_prefix,
                         reviewed_prefix=review_prefix, best_exact_shift_rank=best_exact_rank))
        for hop, compatible in enumerate(matches, 1):
            hoprows.append(dict(path_id=pid, hop=hop, length=len(hops), compatible_rows=len(compatible),
                                reachable_in_order=hop <= order_prefix, generated_prefix=hop <= gen_prefix,
                                ranked_prefix=hop <= rank_prefix, reviewed_prefix=hop <= review_prefix))

    path_reviews = sum(r.reviewed for r in ranked)
    assigned = {s: _matching(options) for s, options in stages.items()}
    for row in refs:
        for stage, hits in assigned.items():
            row[f"{stage}_one_to_one"] = row["path_id"] in hits
    exact = len(assigned["reviewed"])
    summary.update(
        generated_exact=len(assigned["generated"]), ranked_exact=len(assigned["ranked"]),
        reviewed_exact=exact, reviewed_first_route_start=len(assigned["first_start"]),
        path_reviews=path_reviews, unmatched_reviews=path_reviews - exact,
        reviewed_exact_recall=_ratio(exact, summary["completed_references"]),
        reviewed_given_order_recall=_ratio(
            len({row["path_id"] for row in refs if row["reviewed_one_to_one"]
                 and row["order_prefix"] == row["length"]}), summary["order_observable"]),
    )
    return summary, refs, hoprows


def evaluate_all(predictions, out, aggregates=None, archive=p.ARCHIVE):
    import polars as pl

    comparisons, waterfalls, shifts, all_hops, audits, tcp_beam = [], [], [], {}, [], None
    verified = {name: p.verify(Path(predictions) / name, name) for name in p.DATASETS}
    for name, config in p.DATASETS.items():
        pred = Path(predictions) / name
        receipt = verified[name]
        frame, edges = p.load_events(name, archive)
        records = pl.read_parquet(pred / "candidates.parquet").to_dicts()
        paths = [c.Proposed(tuple(r["indices"]), tuple(r["hosts"]), r["candidate_id"]) for r in records]
        packed_ranks = p.read_json(pred / "rankings.json")
        # The scorer never imports or reads this reference source.
        historical_truth = archive / name / "truth_audit.json"
        if p.file_sha(historical_truth) != TRUTH_FILES[name]:
            raise ValueError(f"Unrecognized historical reference file: {name}")
        truth = p.read_json(historical_truth)
        if truth["truth_sha256"] != p.sha_bytes(p.pack(truth["references"])):
            raise ValueError(f"Historical reference digest mismatch: {name}")
        refs = truth["references"]
        if name == "picodomain_transport":
            tcp_beam = dict(dataset=name, grade=config["grade"], status="exploratory_post_join_diagnostic",
                            **beam_diagnostic(edges, refs[0], paths, p.POLICY))
        local_hops, local_refs = [], []
        for arm in p.ARMS:
            rank = packed_ranks[arm]
            rankrows = [c.Ranked(paths[r["index"]], r["score"], r["shift_start"], r["rank"], r["reviewed"])
                        for r in rank["routes"]]
            total, refrows, hoprows = assess(edges, refs, paths, rankrows)
            meta = dict(dataset=name, grade=config["grade"], model=arm)
            y = dict(**meta, operating_point="retrospective_shift_top5", shifts=len(config["shifts"]),
                     eligible_events=sum(edges[i].eligible for i in range(len(frame))), candidates=len(paths),
                     ranked_routes=len(rankrows), **total)
            comparisons.append(y)
            local_refs.extend(dict(**meta, **row) for row in refrows)
            local_hops.extend(dict(**meta, **row) for row in hoprows)
            waterfalls.append({k: y[k] for k in (*meta, "documented_references", "excluded_failed",
                "completed_references", "first_hop_observable", "all_hops_observable", "order_observable",
                "generated_exact", "ranked_exact", "reviewed_exact", "reviewed_first_route_start")})
            shifts.extend(dict(**meta, **row) for row in rank["workload"])
        for row in local_hops:
            identity = {key: row[key] for key in ("dataset", "grade", "model", "hop", "length")}
            bucket = all_hops.setdefault(tuple(identity.values()), dict(**identity, reference_hops=0,
                individually_observable=0, compatible_rows=0, reachable_in_order=0,
                generated_prefix=0, ranked_prefix=0, reviewed_prefix=0))
            bucket["reference_hops"] += 1
            bucket["individually_observable"] += bool(row["compatible_rows"])
            for key in ("compatible_rows", "reachable_in_order", "generated_prefix", "ranked_prefix",
                        "reviewed_prefix"):
                bucket[key] += row[key]
        destination = Path(out) / name
        destination.mkdir(parents=True, exist_ok=True)
        p.write_csv(destination / "reference_diagnostics.csv", local_refs)
        p.write_csv(destination / "hop_waterfall.csv", local_hops)
        audits.append(dict(dataset=name, reference_sha256=truth["truth_sha256"],
                           truth_audit_sha256=p.file_sha(historical_truth),
                           prediction_receipt_sha256=p.file_sha(pred / "prediction_receipt.json"),
                           candidate_sha256=receipt["files"]["candidates.parquet"],
                           search=receipt["search"]))

    def write_tables(destination):
        destination.mkdir(parents=True, exist_ok=True)
        for filename, rows in (("comparison.csv", comparisons), ("waterfall.csv", waterfalls),
                               ("shift_workload.csv", shifts), ("hop_waterfall.csv", list(all_hops.values()))):
            p.write_csv(destination / filename, rows)
        (destination / "tcp_beam_audit.json").write_bytes(p.pack(tcp_beam))
        (destination / "analysis_receipt.json").write_bytes(p.pack({
            "protocol_sha256": p.file_sha(p.METHOD), "datasets": audits,
            "evaluation_sha256": p.file_sha(Path(__file__)),
            "aggregate_sha256": {n: p.file_sha(destination / n) for n in (
                "comparison.csv", "waterfall.csv", "shift_workload.csv", "hop_waterfall.csv",
                "tcp_beam_audit.json")}}))

    write_tables(Path(out))
    if aggregates:
        write_tables(Path(aggregates))
    return comparisons


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--predictions", type=Path, default=OUT / "prediction")
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--publish-aggregates", type=Path,
                        help="Optional explicit output directory for aggregate CSV and receipt")
    args = parser.parse_args()
    for row in evaluate_all(args.predictions, args.out, args.publish_aggregates):
        print(row["dataset"], row["model"], "generated/ranked/reviewed",
              row["generated_exact"], row["ranked_exact"], row["reviewed_exact"],
              "out of", row["completed_references"])


if __name__ == "__main__":
    main()

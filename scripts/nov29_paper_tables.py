"""Regenerate Phase 3 TeX from the explicitly indexed publication aggregates."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path

PICO = {"pico-auth": "Target NTLM", "pico-tcp": "Completed TCP"}
ARMS = {"history_xgb": "History XGBoost", "tgnn": "Temporal GNN",
        "tgnn_xgb_stack": "TGNN--XGBoost"}


def read_rows(base: Path, name: str) -> list[dict[str, str]]:
    with (base / "evidence" / name).open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def read_json(base: Path, name: str) -> dict:
    return json.loads((base / "evidence" / name).read_bytes())


def evidence_sha(base: Path, name: str) -> str:
    return hashlib.sha256((base / "evidence" / name).read_bytes()).hexdigest()


def one(rows: list[dict[str, str]], **criteria: str) -> dict[str, str]:
    found = [row for row in rows if all(row[key] == str(val) for key, val in criteria.items())]
    if len(found) != 1:
        raise ValueError(f"Expected one row for {criteria}: found {len(found)}")
    return found[0]


def check_index(base: Path) -> None:
    receipt = json.loads((base / "evidence-index.json").read_bytes())
    names = set()
    for item in receipt["members"]:
        name = item["name"]
        if Path(name).name != name or name in names:
            raise ValueError(f"Invalid or duplicate member name {name}")
        names.add(name)
        actual = evidence_sha(base, name)
        if actual != item["sha256"]:
            raise ValueError(f"Digest does not match the publication index: {name}")
    if names != {p.name for p in (base / "evidence").iterdir() if p.is_file()}:
        raise ValueError("Unindexed or missing publication evidence")


def tex_row(*cells: object) -> str:
    return " & ".join(map(str, cells)) + r" \\"


def fraction(row: dict[str, str], num: str, den: str = "references") -> str:
    return f"{int(row[num])}/{int(row[den])}" if int(row[den]) else r"\na"


def tex_number(value: str | int) -> str:
    return f"{int(value):,}"


def lanl(base: Path, defs: dict[str, str]) -> None:
    rows = read_rows(base, "supervised-shadow.csv")
    matched_lanl_rows = []
    for arm, title in (
        ("graph", "Supervised temporal GNN"), ("xgb_history", "History XGBoost"),
        ("neural_no_graph", "Neural, no neighbors"), ("logistic", "Logistic, current event"),
        ("xgb_current", "XGBoost, current event"),
    ):
        row = one(rows, cohort="lanl_test", arm=arm)
        defs["LanlEvents"] = tex_number(row["events"])
        defs["LanlPositive"] = tex_number(row["positives"])
        if int(row["matches"]) + int(row["unmatched"]) != int(row["alerts"]):
            raise ValueError("LANL test alerts fail count reconciliation")
        matched_lanl_rows.append(tex_row(title, f"{float(row['average_precision']):.6f}",
                                         row["alerts"], row["matches"], row["unmatched"]))
    broader = one(read_rows(base, "lanl-full-seed42.csv"), model="xgboost_supervised")
    if (tex_number(broader["test_events"]), tex_number(broader["test_positives"])) != (
        defs["LanlEvents"], defs["LanlPositive"]
    ):
        raise ValueError("Broader LANL reference does not match test population")
    matched_lanl_rows.extend((r"\midrule", tex_row("Earlier broader XGBoost",
                             f"{float(broader['test_AP']):.6f}",
                             broader["test_alerts"], broader["tp"], broader["fp"])))
    defs["PhaseLanlRows"] = "\n".join(matched_lanl_rows)

    rank_rows = read_rows(base, "multisite-ranking.csv")
    cohorts = ["rba", "guzu", "synthetic_time"]
    precision = [7, 6, 6]
    transfer = []
    for regime, arm, label in (
        ("multi_source", "tgnn", "Multi-source TGNN"),
        ("multi_source", "history_xgb", "Multi-source history XGBoost"),
        ("multi_source", "tgnn_xgb_stack", "Multi-source TGNN--XGBoost"),
        ("multi_source", "tree_only_stack", "Multi-source tree-only stack"),
        ("lanl_only", "tgnn", "LANL-only TGNN"),
    ):
        group = [one(rank_rows, cohort=c, endpoint="label", arm=arm, regime=regime) for c in cohorts]
        transfer.append(tex_row(label, *(f"{float(row['average_precision']):.{n}f}"
                                        for row, n in zip(group, precision))))
    transfer.append(r"\midrule")
    transfer.append(tex_row("Marked / total events",
                            *(f"{tex_number(row['positives'])}/{tex_number(row['events'])}" for row in group)))
    defs["PhaseTransferRows"] = "\n".join(transfer)


def pico(base: Path, defs: dict[str, str]) -> None:
    coverage = read_json(base, "pico-coverage.json")
    cover_rows, compare_rows, rank_rows = [], [], []
    compact: dict[str, list[str]] = {a: [] for a in ARMS}
    for short, cover_key in zip(PICO, ("strict_auth", "tcp_flow_secondary")):
        comparisons = read_rows(base, f"{short}-comparison.csv")
        ranks = read_rows(base, f"{short}-rank-intervals.csv")
        cov = coverage[cover_key]
        parent = read_json(base, f"{short}-prediction-receipt.json")
        hops = cov["directed_rows_within_operator_timing"]
        label = PICO[short]
        refs = len(coverage["reference"])
        if len(comparisons) != 6 or refs != 1 or len(hops) != 3:
            raise ValueError("Unexpected PicoDomain public case design")
        if (parent["events"] != cov["row_count"] or parent["hosts"] != cov["host_count"]
                or not parent["cold_state"]
                or parent["model_receipt_sha256"] != evidence_sha(base, "pico-source-model-receipt.json")):
            raise ValueError(f"PicoDomain frozen prediction receipt/coverage disagree: {short}")
        cover_rows.append(tex_row(label, tex_number(cov["row_count"]), cov["host_count"],
                                  *hops, f"{int(all(hops))}/{refs}"))
        for arm, title in ARMS.items():
            cells = []
            for policy in ("frozen", "one_percent"):
                row = one(comparisons, model=arm, policy=policy)
                if int(row["eligible_events"]) != cov["row_count"] or int(row["references"]) != refs:
                    raise ValueError("PicoDomain evidence and denominator mismatch")
                if row["first_hits"] != "0" or row["full_hits"] != "0":
                    raise ValueError("PicoDomain results disagree with the historical null text")
                if policy == "frozen" and any(row[key] != "0" for key in ("event_alerts", "path_reviews")):
                    raise ValueError("Historical source rule text requires zero reviewed cases")
                cells.extend((f"{row['event_alerts']}/{row['path_reviews']}",
                              fraction(row, "first_hits"), fraction(row, "full_hits")))
            compare_rows.append(tex_row(f"{label}: {title}", *cells))
            rank = one(ranks, model=arm, hop="1")
            earliest, latest = (int(rank[f"best_rank_{edge}"]) for edge in ("low", "high"))
            if earliest <= int(row["review_budget"]) or earliest > latest:
                raise ValueError("Historical first-hop ties do not support the reported exclusion")
            compact[arm].extend((
                f"{tex_number(earliest)}--{tex_number(latest)}",
                f"{row['chosen_at_boundary']}/{row['boundary_ties']}",
            ))
        compare_rows.append(r"\addlinespace[3pt]")
        defs["Pico" + ("Auth" if short == "pico-auth" else "Flow") + "First"] = fraction(row, "first_hits")
        defs["Pico" + ("Auth" if short == "pico-auth" else "Flow") + "Full"] = fraction(row, "full_hits")
    for arm, title in ARMS.items():
        rank_rows.append(tex_row(title, *compact[arm]))
    source = read_json(base, "pico-source-model-receipt.json")
    history, graph, stack = (source["rules"][arm] for arm in ARMS)
    if (history["achieved_alert_count"] != graph["achieved_alert_count"]
        or stack["achieved_alert_count"] != 0 or stack["threshold_semantics"] != "strict"):
        raise ValueError("Pico source rule receipt contradicts the tie narrative")
    defs.update(PicoSourceAlerts=tex_number(graph["achieved_alert_count"]),
                PicoCalibrationN=tex_number(graph["validation_event_count"]),
                PhasePicoCoverage="\n".join(cover_rows),
                PhasePicoRows="\n".join(compare_rows[:-1]),
                PhasePicoRanks="\n".join(rank_rows))


def paths(base: Path, defs: dict[str, str]) -> None:
    path_receipt = read_json(base, "phase3-path-receipt.json")
    for original, bundled in (
        ("comparison.csv", "phase3-path-comparison.csv"),
        ("hop_waterfall.csv", "phase3-path-hop-waterfall.csv"),
        ("waterfall.csv", "phase3-path-waterfall.csv"),
        ("shift_workload.csv", "phase3-path-workload.csv"),
        ("tcp_beam_audit.json", "phase3-path-tcp-beam-audit.json"),
    ):
        if path_receipt["aggregate_sha256"][original] != evidence_sha(base, bundled):
            raise ValueError(f"Path analysis receipt digest does not match {original}")
    rows = read_rows(base, "phase3-path-comparison.csv")
    hops = read_rows(base, "phase3-path-hop-waterfall.csv")
    models = ("pair_rarity", "tgnn", "history_xgb", "tgnn_xgb_stack")
    body, workload = [], []
    for dataset, label in (("picodomain", "Pico NTLM"),
                           ("picodomain_transport", "Pico TCP"),
                           ("authchain_v2_control", "AuthChain v2")):
        arms = [one(rows, dataset=dataset, model=model) for model in models]
        common = ("shifts", "eligible_events", "candidates", "ranked_routes", "documented_references",
                  "excluded_failed", "completed_references", "order_observable", "generated_exact",
                  "reviewed_exact", "reviewed_first_route_start", "path_reviews")
        if len({tuple(row[k] for k in common) for row in arms}) != 1:
            raise ValueError(f"Path-common published endpoints diverge for {dataset}")
        ranked = [int(row["ranked_exact"]) for row in arms]
        if ranked[0] != ranked[1] or ranked[2] != ranked[3]:
            raise ValueError(f"Unexpected ordering of reported ranked outcomes: {dataset}")
        r = arms[0]
        n = int(r["completed_references"])
        if n + int(r["excluded_failed"]) != int(r["documented_references"]):
            raise ValueError("Completed and excluded references must rebuild documented count")
        if int(r["reviewed_exact"]) or int(r["reviewed_first_route_start"]):
            raise ValueError("Phase 3 full-path narrative is locked to the archived null")
        for arm in arms:
            waterfall = [int(arm[k]) for k in ("completed_references", "all_hops_observable",
                         "order_observable", "generated_exact", "ranked_exact", "reviewed_exact")]
            if any(a < b for a, b in zip(waterfall, waterfall[1:])):
                raise ValueError("Path waterfall counts rise across nested stages")
            if int(arm["path_reviews"]) != int(arm["unmatched_reviews"]) + int(arm["reviewed_exact"]):
                raise ValueError("Reviewed route counts do not reconcile")
        body.append(tex_row(label, r["documented_references"], r["excluded_failed"],
                            r["order_observable"], r["generated_exact"],
                            f"{ranked[0]}/{ranked[2]}" if ranked[0] != ranked[2] else ranked[0],
                            f"{r['reviewed_exact']}/{n}", r["shifts"]))
        workload.append(tex_row(label, *(tex_number(r[k]) for k in ("eligible_events", "candidates",
                                  "ranked_routes", "path_reviews")), f"{r['reviewed_first_route_start']}/{n}"))

    for dataset, max_prefix in (("picodomain", 1), ("picodomain_transport", 2)):
        for arm in models:
            public = [row for row in hops if row["dataset"] == dataset and row["model"] == arm]
            got = max(int(row["hop"]) for row in public if row["generated_prefix"] == "1")
            if got != max_prefix or any(row["ranked_prefix"] != "0" for row in public):
                raise ValueError("Public generated or ranked prefix evidence changed")
    defs.update(PhasePathRows="\n".join(body), PhasePathWorkload="\n".join(workload))
    beam = read_json(base, "phase3-path-tcp-beam-audit.json")
    if beam["retained_compatible_exact_at_terminal_event"] or beam["compatible_terminal_events"] != 1:
        raise ValueError("TCP beam evidence has changed")
    defs.update(TcpPrefixCount=tex_number(beam["retained_compatible_proper_prefixes"]),
                TcpValidExtensions=tex_number(beam["valid_extensions_at_terminal_event"]),
                TcpTerminalKept=tex_number(beam["retained_at_terminal_event_and_length"]),
                TcpTerminalStartLead=tex_number(beam["retained_start_min_lead_seconds"]),
                TcpGap=tex_number(beam["valid_extension_gap_seconds"][0]))

    rows = read_rows(base, "phase3-prefix-comparison.csv")
    families = read_rows(base, "phase3-prefix-family-counts.csv")
    prefix_receipt = read_json(base, "phase3-prefix-receipt.json")
    if (prefix_receipt["policy_sha256"] != evidence_sha(base, "phase3-prefix-config.json")
        or prefix_receipt["frozen_models_receipt_sha256"] != evidence_sha(base, "pico-source-model-receipt.json")):
        raise ValueError("Synthetic prefix receipts do not match the locked policy and frozen model")
    prefix = []
    for arm, label in (("path_xgb", "Frozen history-tree scores"),
                       ("path_xgb_plus_frozen_tgnn", "History-tree and TGNN scores")):
        row = one(rows, arm=arm)
        detail = [r for r in families if r["arm"] == arm]
        seen = set(r["family"] for r in detail)
        if len(detail) != len(seen) or len(seen) != 4:
            raise ValueError("Expected four separately named evaluation families")
        for csv_key, family_key in (("incident_prefixes", "references"),
                                    ("available_exact_prefixes", "available"),
                                    ("exact_prefix_hits", "reviewed_hits")):
            if int(row[csv_key]) != sum(int(r[family_key]) for r in detail):
                raise ValueError(f"Prefix aggregate does not match family counts: {csv_key}")
        if row["reviewed"] != row["budget_per_8h"] or row["budget_per_8h"] != "5" or row["shifts"] != "1":
            raise ValueError("Prefix study budget or realized workload changed")
        hit_fraction = fraction(row, "exact_prefix_hits", "incident_prefixes")
        prefix.append(tex_row(label, tex_number(row["candidates"]), row["candidate_ap"],
                              row["reviewed"], hit_fraction))
        expected_hits = 0 if arm == "path_xgb" else 4
        if int(row["exact_prefix_hits"]) != expected_hits:
            raise ValueError("Synthetic study hit count does not support manuscript text")
    defs.update(PhasePrefixRows="\n".join(prefix), PrefixHits=hit_fraction)


def pilot(base: Path, defs: dict[str, str]) -> None:
    receipt = read_json(base, "pilot-verification.json")
    qa = receipt["browser_qa"]
    if (qa["status"] != "verified" or qa["generated_records"] != 7
        or qa["rule_leads"] != 2 or qa["reviewed_and_reopened_cases"] != 1
        or "rule-only workspace" not in receipt["mode"]):
        raise ValueError("Pilot receipt does not match the walkthrough narrative")
    defs.update(PilotRuntime=receipt["embedded_python"], PilotMembers=tex_number(receipt["files_verified"]),
                PhasePilotRows="\n".join(tex_row(label, tex_number(qa[field]) + units)
                    for label, field, units in (
                        ("Generated authentication records", "generated_records", ""),
                        ("Rule-only leads", "rule_leads", ""),
                        ("Reviewed and reopened cases", "reviewed_and_reopened_cases", ""),
                        ("Browser page errors", "browser_errors", ""),
                        ("Browser external requests", "browser_external_requests", ""),
                        ("Cold start to process health", "startup_ms", " ms"),
                        ("Finalized input to accepted-count banner", "first_browser_visible_ms", " ms"),
                        ("Restart to process health", "restart_ms", " ms"),
                    )))
    shadow = qa["legacy_auth_shadow_replay"]
    if ("not live pilot scoring" not in shadow["mode"] or shadow["case_writes"] != 0
        or shadow["input_rows"] != shadow["scored"] + shadow["unknown_outcomes"]
        or shadow["scored"] != shadow["warm_up_scored"] + shadow["post_warm_up_scored"]):
        raise ValueError("Optional legacy replay evidence is invalid")
    defs.update(ShadowTotal=tex_number(shadow["input_rows"]),
                ShadowWarm=tex_number(shadow["warm_up_scored"]),
                ShadowScored=tex_number(shadow["post_warm_up_scored"]),
                ShadowFlags=tex_number(shadow["post_warm_up_flags"]),
                ShadowUnknown=tex_number(shadow["unknown_outcomes"]))
    load = read_json(base, "spool-load-verification.json")
    if (len({load["events"], load["rows_seen"], load["delivered"]}) != 1
        or any(load[k] != 0 for k in ("conflicts", "duplicates", "rejects"))
        or load["unique_events_after_restart"] != load["delivered"]):
        raise ValueError("Pilot backlog receipt does not support complete count reconciliation")
    defs.update(SpoolDelivered=tex_number(load["delivered"]), SpoolAliases=tex_number(load["hosts"]),
                SpoolEventSpan=tex_number(load["event_seconds"]),
                SpoolDrain=f"{float(load['wall_clock_seconds_to_observed_drain']):.3f}",
                SpoolRate=f"{float(load['observed_events_per_second']):.1f}",
                SpoolLeads=tex_number(load["rule_leads_after_restart"]))


def generate(base: Path) -> str:
    check_index(base)
    defs: dict[str, str] = {}
    lanl(base, defs)
    pico(base, defs)
    paths(base, defs)
    pilot(base, defs)
    return "% Generated from indexed evidence by nov29_paper_tables.py.\n" + "".join(
        f"\\newcommand{{\\{key}}}{{%\n{val}}}\n" for key, val in defs.items()
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    opts_group = parser.add_mutually_exclusive_group(required=True)
    opts_group.add_argument("--check", action="store_true", help="check the included generated table text")
    opts_group.add_argument("--write", action="store_true", help="regenerate phase3-tables.tex")
    args = parser.parse_args()
    base = Path(__file__).resolve().parent
    out = base / "phase3-tables.tex"
    content = generate(base).encode("utf-8")
    if args.check and out.read_bytes() != content:
        raise ValueError("Generated table bytes differ from the extracted source table")
    if args.write:
        out.write_bytes(content)
    print("Phase 3 aggregate verification and table generation passed.")


if __name__ == "__main__":
    main()

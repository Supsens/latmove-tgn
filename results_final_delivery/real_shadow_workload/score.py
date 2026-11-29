"""Score a frozen nonempty shadow prefix once, retaining aggregate information only."""
import argparse
import json
from collections import Counter
from time import perf_counter

import polars as pl
import torch

from .workload import BUILD, ROOT, check_sha

MODEL = ROOT / "results_final_delivery/supervised_temporal_shadow_v1/model"
FROZEN_MODEL_METADATA = "90a8a3ecca54250606e07b8f02ea2808ff7c9b9fc5817c287c395e92ad9b9f37"
TARGET = ROOT / "results_final_delivery/real_shadow_workload_v1"


def describe_flags(rows, flags):
    if not rows or len(rows) != len(flags):
        raise ValueError("a nonempty, row-aligned workload is required")
    pair = lambda r: (r["source_host"], r["destination_host"])
    flagged = [r for r, f in zip(rows, flags, strict=True) if f]
    return dict(admitted_edges=len(rows), unique_hosts=len({h for r in rows for h in pair(r)}),
        unique_directed_pairs=len({pair(r) for r in rows}), flagged_edges=len(flagged),
        success_events=sum(r["success"] for r in rows),
        failure_events=sum(not r["success"] for r in rows),
        unique_flagged_directed_pairs=len({pair(r) for r in flagged}),
        flags_per_1000_admitted_events=1000*len(flagged)/len(rows),
        first_observed_eligible_epoch_s=rows[0]["timestamp"],
        last_observed_eligible_epoch_s=rows[-1]["timestamp"])


def score_once(expected_audit_sha):
    from results_final_delivery.supervised_temporal_shadow import network

    if TARGET.exists():
        raise FileExistsError("Existing release; refusing to rescore or overwrite")
    metadata = (BUILD/"selection.json").read_bytes()
    check_sha(metadata, expected_audit_sha)
    audit = json.loads(metadata)
    data = (BUILD/"normalized.jsonl").read_bytes()
    check_sha(data, audit["normalized_sha256"])
    rows = [json.loads(line) for line in data.splitlines()]
    if not rows or len(rows) != audit["admitted_records"]:
        raise ValueError("no eligible workload or mismatch with frozen audit")
    check_sha((MODEL/"model.json").read_bytes(), FROZEN_MODEL_METADATA)
    torch.set_num_threads(2)
    detector = network.load_detector(MODEL)
    frame = pl.DataFrame(rows)
    started = perf_counter()
    scores, flags = network.score_events(detector, frame)
    elapsed = perf_counter() - started
    if not torch.isfinite(torch.as_tensor(scores)).all():
        raise ValueError("non-finite score")
    report = describe_flags(rows, flags)
    report.update(run_kind="unlabeled_workload_only", starting_state="cold", scorer_threads=2,
        scorer_wall_seconds=elapsed, measured_scorer_events_per_second=len(rows)/elapsed,
        selection_json_sha256=expected_audit_sha, model_json_sha256=FROZEN_MODEL_METADATA,
        model_weights_sha256=detector.metadata["model_sha256"],
        scorer_code_sha256=check_sha((ROOT/"results_final_delivery/supervised_temporal_shadow/network.py").read_bytes()),
        threshold=detector.metadata["threshold"], threshold_semantics=detector.metadata["threshold_semantics"],
        auth_token_counts=dict(Counter(r["authentication_type"] for r in rows)),
        logon_type_counts=dict(Counter(r["logon_type"] for r in rows)),
        auth_oov=sum(r["authentication_type"].casefold() not in detector.vocab.auth for r in rows),
        logon_oov=sum(r["logon_type"].casefold() not in detector.vocab.logon for r in rows),
        caveat="Not a complete time window; no hostile labels or alert-fate adjudication.")
    TARGET.mkdir()
    (TARGET/"selection.json").write_bytes(metadata)
    (TARGET/"workload.json").write_text(json.dumps(report,indent=2)+"\n", encoding="utf-8")
    print(json.dumps(report,indent=2))


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expect-audit-sha256", required=True)
    score_once(parser.parse_args().expect_audit_sha256)

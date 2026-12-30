"""Source-pinned orchestration of the interrupted flow run, without trainer edits.

Execute this file directly. Research imports are bound to the archived source
root; the new controller only reorders independent work and audits its outputs.
"""

import argparse
import hashlib
import importlib
import json
import math
import os
import sys
import time
from dataclasses import asdict
from pathlib import Path

TRAINING_ZIP_SHA256 = "a9919dfea76cb37b78aff789e18b7f2aeaa351d4a8d7576c9f7d6d939f30d489"
DATASET_HASH = "57abf56c908e13c03de517c7ebc82d44968d901d0880c35ff4402d43ff62b85f"
VARIANTS = ("tgn_gru_mean", "star_tgn_hybrid", "star_tgn_hybrid_no_risk",
            "star_tgn_hybrid_no_path", "star_tgn_hybrid_no_sequence")
CORE = ("tgn_attn", "gru", *VARIANTS)
CONTROLS = ("tgn", "xgboost_supervised", "rarity", "isolation_forest")


def digest(path):
    with Path(path).open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def dump(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, allow_nan=False), encoding="utf-8")
    temporary.replace(path)


def status_for_returncode(code):
    return "complete" if code == 0 else "interrupted" if code in (75, 124, -15) else "failed"


def work_plan(seeds, stages=("core", "controls")):
    if not seeds or len(set(seeds)) != len(seeds) or any(s not in range(42, 47) for s in seeds):
        raise ValueError("seeds must be unique members of 42..46")
    if (not stages or len(set(stages)) != len(stages)
            or any(stage not in ("core", "controls") for stage in stages)):
        raise ValueError("stages must be a unique subset of core,controls")
    # This ordering depends on cached progress, never on observed test results.
    return [(seed, stage, models) for seed in sorted(seeds)
            for stage, models in (("core", ("tgn_attn", "gru")), ("controls", CONTROLS))
            if stage in stages]


def load_archived_runner(source):
    source = Path(source).resolve()
    sys.path[:0] = [str(source / "src"), str(source)]
    runner = importlib.import_module("cloud.star_v3.run_matrix")
    for name, module in list(sys.modules.items()):
        if (name.startswith(("cloud.star_v3.", "latmove_tgn."))
                and getattr(module, "__file__", None)
                and not Path(module.__file__).resolve().is_relative_to(source)):
            raise ValueError(f"research module not from archived source: {name}")
    return runner


def cache_audit(runner, data, cache, epochs=20, seeds=(42,)):
    from latmove_tgn.models.star_tgn_hybrid import network_fingerprint
    from latmove_tgn.training.checkpoint import load_torch_checkpoint
    from latmove_tgn.training.hybrid_trainer import (
        clean_batches,
        restore_payload,
        training_signature,
    )

    train, validation = data["train"], data["validation"]
    labels = str([e.label for b in validation for e in b.events.events])
    clean = clean_batches(train)
    result, found = [], set()
    actual = {p.resolve() for p in Path(cache).glob("*/*/training.pt")}
    for name in ("tgn_attn", "gru", "tgn"):
        model_checkpoints = {p for p in actual if p.parent.parent.name == name}
        for seed in seeds:
            for hp in runner.GRID:
                if model_checkpoints.issubset(found):
                    break
                model = runner.NEURAL[name](seed=seed, epochs=epochs, device="cpu", **hp)
                key = hashlib.sha256((training_signature(train, model)
                    + training_signature(validation, model) + labels).encode()).hexdigest()[:20]
                work = Path(cache) / name / key
                checkpoint = work / "training.pt"
                if not checkpoint.exists():
                    continue
                found.add(checkpoint.resolve())
                saved = load_torch_checkpoint(checkpoint)
                expected = hashlib.sha256((training_signature(clean, model)
                    + training_signature(validation, model) + labels + "3").encode()).hexdigest()
                if saved["signature"] != expected:
                    raise ValueError(f"resume signature mismatch: {name}/{key}")
                restore_payload(model, saved["model"])
                optimizer = runner.torch.optim.Adam(model.network.parameters(), lr=model.learning_rate)
                optimizer.load_state_dict(saved["optimizer"])
                if not 0 <= saved["next_batch"] <= len(clean) or not 0 <= saved["epoch"] <= epochs:
                    raise ValueError("checkpoint epoch/batch cursor is outside the prepared stream")
                fingerprint = network_fingerprint(model.network)
                recovered_export = False
                if saved["completed"]:
                    if not (work / "expert.pt").exists():
                        # The trainer commits training.pt before expert.pt. A kill
                        # between those writes must not require refitting weights.
                        model.save(work / "expert.pt")
                        recovered_export = True
                    expert = runner.NEURAL[name].load(work / "expert.pt")
                    if network_fingerprint(expert.network) != fingerprint:
                        raise ValueError("completed optimizer/exported expert fingerprint mismatch")
                result.append({"model": name, "seed": seed, "configuration": hp,
                    "path": checkpoint.relative_to(cache).as_posix(),
                    "sha256": digest(checkpoint), "signature": expected,
                    "state": "complete" if saved["completed"] else "interrupted",
                    "epoch": saved["epoch"], "next_batch": saved["next_batch"],
                    "steps": saved["steps"], "parameter_fingerprint": fingerprint,
                    "recovered_missing_expert_export": recovered_export})
    if actual != found:
        raise ValueError("cache contains unidentified checkpoints; refusing ambiguous resume")
    return result


def audit_selections(output, grid):
    result = []
    for name in ("tgn_attn", "gru", "tgn", "hybrid"):
        path = output / f"{name}-selection.json"
        if not path.exists():
            continue
        payload = json.loads(path.read_text())
        trials = payload["trials"]
        if (payload.get("selection_split") != "validation"
                or len(trials) != len(grid)
                or [row["configuration"] for row in trials] != grid
                or any(not math.isfinite(row["validation_ap"]) for row in trials)
                or payload["chosen"] != max(trials, key=lambda row: row["validation_ap"])["configuration"]):
            raise ValueError(f"invalid frozen validation selection: {name}")
        result.append({"model": name, "sha256": digest(path), "chosen": payload["chosen"]})
    return result


def audit_results(output, expected):
    import numpy as np
    import polars as pl

    from latmove_tgn.evaluation.event_metrics import compute_event_metrics
    from latmove_tgn.evaluation.thresholds import (
        apply_alert_threshold,
        select_threshold_for_alert_budget,
    )
    from latmove_tgn.models.star_tgn_hybrid import STARTGNHybridScorer, network_fingerprint

    rows, streams, manifests = [], {}, {}
    required = {"manifest.json", "scores.parquet", "validation_scores.parquet",
                "event_metrics.json", "checkpoint/model.pt", "alerts.parquet",
                "paths.json", "path_metrics.json"}
    for run_id in expected:
        run = output / "runs" / run_id
        if not (run / "complete.json").exists():
            continue
        marker = json.loads((run / "complete.json").read_text())
        if not required.issubset(marker["artifact_hashes"]):
            raise ValueError("missing required completion hashes")
        for name, checksum in marker["artifact_hashes"].items():
            target = (run / name).resolve()
            if not target.is_relative_to(run.resolve()) or digest(target) != checksum:
                raise ValueError(f"completed artifact hash/path mismatch: {run_id}/{name}")
        manifest = json.loads((run / "manifest.json").read_text())
        if (manifest["dataset_hash"] != DATASET_HASH or manifest["run_id"] != run_id
                or f"{manifest['model_name']}-s{manifest['seed']}" != run_id
                or marker["model"] != manifest["model_name"]
                or marker["seed"] != manifest["seed"]):
            raise ValueError("completed run identity mismatch")
        test = pl.read_parquet(run / "scores.parquet")
        val = pl.read_parquet(run / "validation_scores.parquet")
        for partition, frame in (("test", test), ("validation", val)):
            columns = ["event_id", "timestamp", "label"]
            if partition == "test":
                columns += ["source", "destination"]
            identity = frame.select(columns)
            if (frame["event_id"].n_unique() != frame.height
                    or not frame["timestamp"].is_sorted()
                    or partition in streams and not streams[partition].equals(identity)):
                raise ValueError("flow predictions must use identical chronological events")
            streams[partition] = identity
            protocol = manifest["protocol"]
            if "event_counts" in protocol:
                boundaries = protocol["protocol"]
                lower = boundaries["train_end" if partition == "validation" else "validation_end"]
                upper = boundaries["validation_end" if partition == "validation" else "end_time"]
                if (frame.height != protocol["event_counts"][partition]
                        or frame["label"].sum() != protocol["positive_counts"][partition]
                        or frame["timestamp"].min() < lower or frame["timestamp"].max() >= upper):
                    raise ValueError("prediction counts, positives or split boundaries mismatch")
        rule = select_threshold_for_alert_budget(val["anomaly_score"].to_numpy(), 1000)
        full = asdict(compute_event_metrics(test["label"].to_numpy(),
            test["anomaly_score"].to_numpy(), rule, test["timestamp"].to_numpy()))
        scalar = {k: v for k, v in full.items() if not k.startswith("pr_")}
        if (scalar != manifest["metrics"] or scalar != marker["metrics"]
                or json.loads(json.dumps(full)) != json.loads(
                    (run / "event_metrics.json").read_text())
                or manifest["threshold"] != rule.threshold
                or manifest["threshold_semantics"] != rule.threshold_semantics
                or not np.array_equal(test["is_alert"].to_numpy(),
                    apply_alert_threshold(test["anomaly_score"].to_numpy(), rule))):
            raise ValueError("saved metrics or validation-derived decisions do not regenerate")
        if manifest["model_name"] in VARIANTS:
            model = STARTGNHybridScorer.load(run / "checkpoint/model.pt")
            identities = {"graph": network_fingerprint(model.graph.network),
                          "sequence": network_fingerprint(model.sequence.network)}
            if (identities != manifest["expert_identities"]
                    or identities != model.expert_identities or model.flow_coverage_index != 32):
                raise ValueError("hybrid expert checkpoint/flow feature identity mismatch")
            if manifest["model_name"] == "tgn_gru_mean":
                expected_mean = (test["graph_score"].to_numpy().astype(np.float32) * .5
                    + test["sequence_score"].to_numpy().astype(np.float32) * .5)
                if (model.fusion != "average" or not (test["gate"] == .5).all()
                        or not np.array_equal(expected_mean, test["anomaly_score"].to_numpy())):
                    raise ValueError("mean control is not the exact same-expert float32 mean")
        manifests[run_id] = manifest
        rows.append({"run_id": run_id, "model": manifest["model_name"], "seed": manifest["seed"],
                     "complete_sha256": digest(run / "complete.json"), **scalar})
    for seed in range(42, 47):
        hybrid = manifests.get(f"star_tgn_hybrid-s{seed}")
        mean = manifests.get(f"tgn_gru_mean-s{seed}")
        if hybrid and mean and hybrid["expert_identities"] != mean["expert_identities"]:
            raise ValueError("hybrid and mean do not use identical experts")
    return {"verified_runs": rows, "complete_count": len(rows), "expected_count": len(expected),
            "pending": [name for name in expected if name not in manifests],
            "scope": "descriptive flow evidence; five-seed paired inference remains pending"}


def run(source, dataset, cache, evidence, seeds, audit_only=False, stages=("core", "controls")):
    runner = load_archived_runner(source)
    from latmove_tgn.training.cloud_guard import require_cloud

    require_cloud()
    deadline = float(os.environ.get("STAR_TGN_DEADLINE", "nan"))
    if not math.isfinite(deadline) or not 0 < deadline - time.time() <= 10 * 3600:
        raise ValueError("a future cloud deadline within ten hours is required")
    plan = work_plan(seeds, stages)
    runner.torch.set_num_threads(1)
    output = evidence / "results" / "lanl-flow"
    prepared = json.loads((dataset / "manifest.json").read_text())
    if prepared["dataset_hash"] != DATASET_HASH:
        raise ValueError("unexpected prepared flow dataset")
    data, protocol = runner.load_data(dataset)
    if protocol["flow_coverage_index"] != 32:
        raise ValueError("expected explicit 1800-second flow-coverage feature")
    prior = json.loads((output / "protocol.json").read_text())
    if prior != protocol:
        raise ValueError("resumed data/features/scaling differ from saved protocol")
    dump(evidence / "cache-import-audit.json", cache_audit(
        runner, data, cache, seeds=tuple(range(42, 47))))
    dump(evidence / "selection-audit.json", audit_selections(output, runner.GRID))
    if (not audit_only and "core" in stages and 42 not in seeds
            and not (output / "hybrid-selection.json").exists()):
        raise ValueError("complete and freeze the seed-42 hybrid selection before later seeds")
    del data
    names = (*(CORE if "core" in stages else ()), *(CONTROLS if "controls" in stages else ()))
    expected = [f"{name}-s{seed}" for seed in sorted(seeds) for name in names]
    dump(evidence / "plan.json", {"training_zip_sha256": TRAINING_ZIP_SHA256,
        "dataset_hash": DATASET_HASH, "seeds": sorted(seeds), "expected_runs": expected,
        "stages": plan,
        "legacy_models_deferred": ["star_tgn", "star_tgn_v2", "graphsage", "official_tgn"],
        "ordering_reason": "saved experts allow core comparison before unfinished baseline search"})
    dump(evidence / "result-audit.json", audit_results(output, expected))
    if audit_only:
        return 0
    for seed, stage, models in plan:
        if time.time() >= deadline:
            return 75
        receipt = evidence / f"stage-{seed}-{stage}.json"
        started = time.time()
        dump(receipt, {"state": "running", "started_unix": started, "seed": seed,
                       "models": models, "training_zip_sha256": TRAINING_ZIP_SHA256})
        code, error = 0, None
        try:
            runner.run_dataset(dataset, output, cache, [seed], 20, list(models))
            report = audit_results(output, expected)
            stage_names = CORE if stage == "core" else CONTROLS
            if any(f"{name}-s{seed}" in report["pending"] for name in stage_names):
                raise ValueError("stage returned without all expected completed runs")
            dump(evidence / "result-audit.json", report)
        except runner.TrainingInterrupted as exception:
            code, error = 75, str(exception)
        except Exception as exception:
            code, error = 1, repr(exception)
        dump(receipt, {"state": status_for_returncode(code), "returncode": code,
            "started_unix": started, "finished_unix": time.time(), "seed": seed,
            "models": models, "error": error, "training_zip_sha256": TRAINING_ZIP_SHA256})
        dump(evidence / "result-audit.json", audit_results(output, expected))
        if code:
            return code
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--seeds", default="42,43,44,45,46")
    parser.add_argument("--audit-only", action="store_true")
    parser.add_argument("--stages", default="core,controls")
    args = parser.parse_args()
    raise SystemExit(run(args.source, args.dataset, args.cache, args.evidence,
                         [int(seed) for seed in args.seeds.split(",")], args.audit_only,
                         tuple(args.stages.split(","))))

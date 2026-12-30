"""Bounded archived-source static flow controls, independent of the TGN grid."""

import argparse
import json
import os
import sys
import time
from pathlib import Path


def run(controller, source, dataset, state, seconds):
    sys.path.insert(0, str(controller))
    from runtime.portable.artifacts import write_json
    from runtime.portable.session import provider

    provider()
    from cloud.phase2.flow_continue import DATASET_HASH, audit_results, load_archived_runner

    runner = load_archived_runner(source)
    runner.torch.set_num_threads(1)
    os.environ["STAR_TGN_DEADLINE"] = str(time.time() + seconds)
    prepared = json.loads((dataset / "manifest.json").read_text())
    if prepared["dataset_hash"] != DATASET_HASH:
        raise ValueError("static controls require the unchanged prepared flow dataset")
    output = state / "evidence/results/lanl-flow"
    data, protocol = runner.load_data(dataset)
    if protocol != json.loads((output / "protocol.json").read_text()):
        raise ValueError("static control protocol/scaling differs from the parent snapshot")
    del data
    models = ["rarity", "isolation_forest", "xgboost_supervised"]
    expected = [f"{model}-s42" for model in models]
    write_json(state / "evidence/static-plan.json", {
        "models": models, "seeds": [42], "reason": "independent static controls do not wait for the neural grid",
        "source": "archived source; original run_dataset implementation and defaults",
        "supervision": "XGBoost supervised; rarity and Isolation Forest unsupervised",
        "dataset_hash": DATASET_HASH, "deadline_unix": float(os.environ["STAR_TGN_DEADLINE"]),
    })
    runner.run_dataset(dataset, output, state / "cache", [42], 20, models)
    report = audit_results(output, expected)
    if report["complete_count"] != 3:
        raise ValueError("static control stage returned without all three verified predictions")
    write_json(state / "evidence/static-result-audit.json", report)
    print(json.dumps(report, indent=2), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("controller", "source", "dataset", "state"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--seconds", type=int, default=900)
    args = parser.parse_args()
    run(args.controller, args.source, args.dataset, args.state, args.seconds)

"""Bounded cloud job stages with durable status records and subprocess logs."""

import argparse
import json
import os
import shutil
import subprocess
import time
from pathlib import Path

from latmove_tgn.training.cloud_guard import require_cloud

BASE = "s3://mlcha-2026-908768512420/latmove/star-v3-20261106/results"


def execute(stage, evidence, command, timeout):
    status = evidence / f"{stage}-status.json"
    if status.exists():
        history = evidence / "attempts" / f"{stage}-{time.time_ns()}"
        history.mkdir(parents=True)
        for previous in (status, evidence / f"{stage}.log"):
            if previous.exists():
                shutil.copyfile(previous, history / previous.name)
    start = time.time()
    status.write_text(json.dumps({"state": "running", "started_at": start, "command": command}))
    try:
        with (evidence / f"{stage}.log").open("w") as log:
            result = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, timeout=timeout)
        state = "complete" if result.returncode == 0 else "failed"
        payload = {"state": state, "started_at": start, "finished_at": time.time(),
                   "returncode": result.returncode, "command": command}
    except subprocess.TimeoutExpired:
        payload = {"state": "interrupted", "started_at": start, "finished_at": time.time(),
                   "reason": "stage timeout", "command": command}
    status.write_text(json.dumps(payload, indent=2))
    return payload["state"] == "complete"


def run(stage):
    require_cloud()
    evidence = Path(os.environ["PHASE2_EVIDENCE"])
    evidence.mkdir(parents=True, exist_ok=True)
    python = os.sys.executable
    if stage == "verification":
        return execute(stage, evidence, [python, "-m", "pytest", "tests/phase2", "-q",
                                         "--junitxml", str(evidence / "pytest.xml")], 300)
    if stage == "export":
        dataset = Path("/opt/phase2/runtime/prepared")
        trained = Path("/opt/phase2/runtime/trained")
        prepared_uri = f"{BASE}/004-synthetic/authchain/background-20261106/DCOM/"
        trained_uri = f"{BASE}/004-synthetic/background-20261106-DCOM/runs/tgn-s42/"
        subprocess.run(["aws", "s3", "sync", prepared_uri,
                        str(dataset), "--only-show-errors"], check=True)
        subprocess.run(["aws", "s3", "sync", trained_uri,
                        str(trained), "--only-show-errors"], check=True)
        return execute(stage, evidence, [python, "-m", "cloud.phase2.export_bundle", str(trained),
                                         str(dataset), str(evidence / "trained-bundle"),
                                         "--warm-up-events", "1000"], 600)
    if stage == "lab":
        return execute(stage, evidence, [python, "-m", "cloud.phase2.run_cloud_lab",
                                         str(evidence / "trained-bundle"),
                                         str(evidence / "lab-session01")], 1500)
    if stage == "load":
        return execute(stage, evidence, [python, "-m", "cloud.phase2.measure_stream",
                                         str(evidence / "trained-bundle"),
                                         str(evidence / "load-session01"),
                                         "--seconds", "1800", "--rate", "10"], 2100)
    if stage == "browser":
        return execute(stage, evidence, ["bash", "cloud/phase2/browser_check.sh"], 900)
    raise ValueError(stage)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["verification", "export", "lab", "load", "browser"])
    args = parser.parse_args()
    raise SystemExit(0 if run(args.stage) else 1)

"""Hash-check and merge independent Kaggle snapshot branches without model loads."""

import argparse
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from runtime.portable.artifacts import digest, restore, safe_name, snapshot, write_json  # noqa: E402


def merge(primary_pointer, additional_pointers, state, store, expected_inputs):
    if state.exists():
        raise ValueError("merged-state destination must be new")
    pointers = [Path(primary_pointer), *map(Path, additional_pointers)]
    identities = [json.loads(path.read_text())["identity"] for path in pointers]
    if any(identity != identities[0] for identity in identities[1:]):
        raise ValueError("snapshot inputs/protocol/dependency identities differ")
    if identities[0]["input_sha256"] != expected_inputs:
        raise ValueError("snapshot input hash differs from approved release")
    branches = state.parent / (state.name + "-branches")
    branches.mkdir()
    restored = []
    for index, pointer in enumerate(pointers):
        target = branches / f"branch-{index}"
        restore(pointer, target, identities[0])
        restored.append(target)
    state.mkdir()
    for folder in ("cache", "evidence"):
        target_root = state / folder
        target_root.mkdir()
        owners = {}
        for branch_index, branch in enumerate(restored):
            for source in sorted((branch / folder).rglob("*")):
                if not source.is_file():
                    continue
                relative = source.relative_to(branch / folder)
                safe_name(relative.as_posix())
                # Static controls are intentionally a separate task and carry
                # only their own verified prediction/run artifacts plus the
                # identical immutable protocol. Never import or rewrite a cache.
                if branch_index > 0:
                    if folder == "cache":
                        continue
                    if folder == "evidence" and not (
                            relative.as_posix().startswith("results/lanl-flow/runs/")
                            or relative.as_posix() == "results/lanl-flow/protocol.json"):
                        continue
                    if folder == "evidence" and relative.as_posix().startswith(
                            "results/lanl-flow/runs/"):
                        run_id = relative.parts[3]
                        if not run_id.startswith(("rarity-", "isolation_forest-", "xgboost_supervised-")):
                            continue
                target = target_root / relative
                checksum = digest(source)
                if target.exists():
                    if digest(target) != checksum:
                        raise ValueError(f"conflicting checkpoint/evidence branch file: {folder}/{relative}")
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, target)
                owners[f"{folder}/{relative.as_posix()}"] = checksum
    expected_runs = [f"{name}-s42" for name in
                     ("tgn_attn", "gru", "tgn_gru_mean", "star_tgn_hybrid",
                      "star_tgn_hybrid_no_risk", "star_tgn_hybrid_no_path",
                      "star_tgn_hybrid_no_sequence", "rarity", "isolation_forest",
                      "xgboost_supervised")]
    marker_paths = [state / "evidence/results/lanl-flow/runs" / name / "complete.json"
                    for name in expected_runs]
    write_json(state / "evidence/merge-receipt.json", {
        "inputs": [{"pointer": str(path), "snapshot_sha256": json.loads(path.read_text())["sha256"]}
                   for path in pointers],
        "identity": identities[0], "merged_file_count": len(owners),
        "expected_seed42_models": expected_runs,
        "completed_markers_present": [path.parent.name for path in marker_paths if path.exists()],
        "scope": "byte-verified snapshot merge; model audit and report execute online next",
    })
    result = snapshot(state, store, identities[0])
    shutil.rmtree(branches)
    print(json.dumps({"merged_snapshot": result, "merged_files": len(owners)}, indent=2))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--primary", type=Path, required=True)
    parser.add_argument("--additional", type=Path, action="append", required=True)
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--store", type=Path, required=True)
    parser.add_argument("--input-sha256", required=True)
    args = parser.parse_args()
    merge(args.primary, args.additional, args.state, args.store, args.input_sha256)

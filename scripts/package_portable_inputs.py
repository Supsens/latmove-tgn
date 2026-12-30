"""Copy/package existing artifacts for private notebook upload; no model imports."""

import argparse
import hashlib
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

TRAINING_HASH = "a9919dfea76cb37b78aff789e18b7f2aeaa351d4a8d7576c9f7d6d939f30d489"
WEIGHTS_HASH = "42c5bc4cca174146189ae77bf0f7a2131840c8b216ad26e0fc5c573d9ddbae65"


def digest(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, allow_nan=False), encoding="utf-8")


def package_controller(output):
    """Allowlisted notebook controller; historical launchers are never entry points."""
    paths = []
    for folder in ("src", "tests/phase2", "runtime/portable", "notebooks", "third_party/tgn"):
        for path in (ROOT / folder).rglob("*"):
            if (path.is_file() and "__pycache__" not in path.parts and not path.is_symlink()
                    and (path.suffix in {".py", ".ipynb", ".txt", ".md"}
                         or path.name in {"LICENSE", "LICENSE.txt"})):
                paths.append(path)
    for name in ("__init__", "flow_continue", "flow_sync", "identity", "run_matrix",
                 "regenerate_canonical", "uncertainty", "measure_stream"):
        paths.append(ROOT / f"cloud/phase2/{name}.py")
    paths += [ROOT / "cloud/star_v3/run_matrix.py", ROOT / "pyproject.toml"]
    with ZipFile(output, "w", ZIP_DEFLATED) as archive:
        for path in sorted(set(paths)):
            archive.write(path, path.relative_to(ROOT).as_posix())
    return len(set(paths))


def build(output, cache_root, username, dataset_version=1):
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", username):
        raise ValueError("provide a Kaggle username, not a token or URL")
    if output.exists():
        raise ValueError("release destination must be new")
    output.parent.mkdir(parents=True, exist_ok=True)
    training = ROOT / ".build/flow-session/source.zip"
    weights = ROOT / ".build/phase2-evidence/tgn-s42-model.pt"
    if digest(training) != TRAINING_HASH or digest(weights) != WEIGHTS_HASH:
        raise ValueError("original source/engineering weights differ from recorded SHA-256")
    with tempfile.TemporaryDirectory(prefix="portable-input-", dir=output.parent) as temp:
        staging = Path(temp)
        controller = staging / "controller.zip"
        controller_count = package_controller(controller)
        files = {"controller.zip": controller, "training-source.zip": training,
                  "serving/model.pt": weights}
        for name in ("research-protocol.md", "runtime-amendment-2026-11-15.md"):
            files[f"protocol/{name}"] = ROOT / "docs/phase2" / name
        for name in ("manifest.json", "train.parquet", "validation.parquet", "test.parquet"):
            files[f"dataset/{name}"] = ROOT / ".build/flow-session/lanl-flow" / name
        for name in ("bundle.json", "export-receipt.json"):
            files[f"serving/{name}"] = ROOT / "docs/phase2/evidence/session-01/trained-bundle" / name
        for folder, target in ((cache_root / "cache", "initial-state/cache"),
                               (cache_root / "results", "initial-state/evidence/results")):
            for path in folder.rglob("*"):
                if path.is_file() and path.suffix in {".pt", ".json"}:
                    files[f"{target}/{path.relative_to(folder).as_posix()}"] = path
        if sum(name.endswith("/training.pt") for name in files) != 10:
            raise ValueError("expected all ten original optimizer checkpoints")
        if sum(name.endswith("/expert.pt") for name in files) != 9:
            raise ValueError("expected all nine exported original experts")
        if "initial-state/evidence/results/lanl-flow/protocol.json" not in files:
            raise ValueError("saved flow protocol is required")
        manifest = {"format": "portable-flow-input-v1", "training_source_sha256": TRAINING_HASH,
             "dataset_hash": "57abf56c908e13c03de517c7ebc82d44968d901d0880c35ff4402d43ff62b85f",
             "research_protocol_sha256": digest(files["protocol/research-protocol.md"]),
             "runtime_amendment_sha256": digest(
                 files["protocol/runtime-amendment-2026-11-15.md"]),
            "scope": "byte-preserving transfer package; scientific verification runs online",
            "files": {name: {"sha256": digest(path), "size": path.stat().st_size}
                      for name, path in sorted(files.items())}}
        release = staging / "release"
        dataset = release / "dataset"
        dataset.mkdir(parents=True)
        # Kaggle expands .zip inputs recursively. An opaque suffix preserves the
        # original ZIP byte identity and nested source archives on both providers.
        archive_path = dataset / "portable-flow-inputs.bin"
        with ZipFile(archive_path, "w", ZIP_DEFLATED, compresslevel=1) as archive:
            for name, path in sorted(files.items()):
                archive.write(path, name)
            archive.writestr("manifest.json", json.dumps(manifest, indent=2))
        # Transfer integrity only: no checkpoint deserialization or model execution.
        with ZipFile(archive_path) as archive:
            for name, entry in manifest["files"].items():
                with archive.open(name) as handle:
                    if hashlib.file_digest(handle, "sha256").hexdigest() != entry["sha256"]:
                        raise ValueError(f"packaged bytes differ from source: {name}")
        checksum = digest(archive_path)
        write_json(dataset / "package-receipt.json", {"sha256": checksum,
            "size_bytes": archive_path.stat().st_size, "file_count": len(files),
            "uncompressed_bytes": sum(entry["size"] for entry in manifest["files"].values()),
            "training_source_sha256": TRAINING_HASH,
            "controller_sha256": digest(controller), "controller_file_count": controller_count,
            "optimizer_checkpoints": 10, "exported_experts": 9,
            "archive_member_readback": "passed", "online_verification": "pending"})
        write_json(release / "input-manifest.json", manifest)
        write_json(dataset / "dataset-metadata.json", {
            "id": f"{username}/latmove-flow-inputs-20261115",
            "title": "LatMove Flow Inputs 20261115",
            "licenses": [{"name": "other"}],
            "description": "Private project continuation package. LANL data, third-party code "
                           "and project artifacts retain their original authorship and terms. "
                           "Includes prepared splits, source and saved checkpoints."})
        for provider in ("kaggle", "colab"):
            notebook = json.loads((ROOT / f"notebooks/{provider}_flow_resume.ipynb").read_text(
                encoding="utf-8"))
            for cell in notebook["cells"]:
                cell["source"] = [line.replace("INPUT_SHA256_PLACEHOLDER", checksum)
                                  for line in cell["source"]]
            write_json(release / provider / f"{provider}_flow_resume.ipynb", notebook)
        shutil.copyfile(ROOT / "docs/phase2/online-only-handoff.md", release / "HANDOFF.md")
        write_json(release / "kaggle/kernel-metadata.json", {
            "id": f"{username}/latmove-flow-verify-20261115",
            "title": "LatMove Flow Verify 20261115", "code_file": "kaggle_flow_resume.ipynb",
            "language": "python", "kernel_type": "notebook", "is_private": True,
            "enable_gpu": False, "enable_internet": True,
            "dataset_sources": [f"{username}/latmove-flow-inputs-20261115/{dataset_version}"],
            "competition_sources": [], "kernel_sources": [], "model_sources": []})
        shutil.copyfile(dataset / "package-receipt.json", release / "release-receipt.json")
        release.rename(output)
        print(json.dumps({"release": str(output), "input_sha256": checksum,
                          "bytes": (output / "dataset/portable-flow-inputs.bin").stat().st_size}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--cache-root", type=Path, required=True)
    parser.add_argument("--username", required=True)
    parser.add_argument("--dataset-version", type=int, default=1)
    args = parser.parse_args()
    build(args.output, args.cache_root, args.username, args.dataset_version)

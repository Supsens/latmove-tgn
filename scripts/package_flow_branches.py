"""Package preserved online branch snapshots as one private Kaggle Dataset."""

import argparse
import json
import re
import shutil
import sys
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from runtime.portable.artifacts import digest, safe_name  # noqa: E402


def add_branch(source, destination, branch):
    pointer_path = source / "latmove-output/latest.json"
    pointer = json.loads(pointer_path.read_text(encoding="utf-8"))
    if len(safe_name(pointer["file"]).parts) != 1:
        raise ValueError("snapshot archive must be adjacent to its pointer")
    archive_path = pointer_path.parent / pointer["file"]
    if digest(archive_path) != pointer["sha256"]:
        raise ValueError(f"{branch} snapshot archive hash mismatch")
    with ZipFile(archive_path) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        if manifest["identity"] != pointer["identity"]:
            raise ValueError(f"{branch} pointer/archive identities differ")
    # Flat files survive the CLI's default directory-skip upload behavior.
    shutil.copyfile(pointer_path, destination / f"{branch}-latest.json")
    target = destination / pointer["file"]
    shutil.copyfile(archive_path, target)
    if digest(target) != pointer["sha256"]:
        raise ValueError(f"{branch} packaged snapshot readback mismatch")
    return {"pointer": f"{branch}-latest.json", "snapshot": pointer["file"],
            "sha256": pointer["sha256"], "identity": pointer["identity"],
            "file_count": len(manifest["files"])}


def package(core, static, output, username, dataset_id, version):
    if output.exists():
        raise ValueError("snapshot Dataset package destination must be new")
    if not re.fullmatch(r"[a-zA-Z0-9_-]+/[a-z0-9-]+", dataset_id):
        raise ValueError("dataset ID must be owner/slug")
    if dataset_id.split("/")[0] != username or version < 1:
        raise ValueError("dataset owner/version differs from requested package")
    output.mkdir(parents=True)
    records = {"core": add_branch(core, output, "core"),
               "static": add_branch(static, output, "static")}
    if records["core"]["identity"] != records["static"]["identity"]:
        raise ValueError("core/static snapshots do not share the same input identity")
    for branch, record in records.items():
        record.pop("identity")
    (output / "branch-manifest.json").write_text(json.dumps({"format": "portable-flow-branches-v1",
        "dataset_id": dataset_id, "dataset_version": version,
        "core": records["core"], "static": records["static"],
        "scope": "byte-preserving private online snapshots; no model execution"}, indent=2))
    (output / "dataset-metadata.json").write_text(json.dumps({
        "id": dataset_id,
        "title": "LatMove Flow Branch Snapshots",
        "licenses": [{"name": "other"}],
        "description": "Private hash-verified Kaggle notebook output snapshots for the LatMove flow comparison; retain original project/data/code terms."}, indent=2))
    print(json.dumps({"dataset": dataset_id, "version": version,
                      "core_sha256": records["core"]["sha256"],
                      "static_sha256": records["static"]["sha256"],
                      "bytes": sum(p.stat().st_size for p in output.iterdir() if p.is_file())}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--core", type=Path, required=True)
    parser.add_argument("--static", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--username", required=True)
    parser.add_argument("--dataset-id", required=True)
    parser.add_argument("--version", type=int, default=1)
    args = parser.parse_args()
    package(args.core, args.static, args.output, args.username, args.dataset_id, args.version)

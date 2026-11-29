"""Verify downloaded archive bytes and copy small online receipts; never load models."""

import argparse
import hashlib
import json
import shutil
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from runtime.portable.artifacts import digest, safe_name, write_json  # noqa: E402


def collect(download, output):
    if output.exists():
        raise ValueError("receipt destination must be new")
    pointer_path = download / "latmove-output/latest.json"
    pointer = json.loads(pointer_path.read_text())
    name = safe_name(pointer["file"])
    if len(name.parts) != 1:
        raise ValueError("snapshot must be adjacent to pointer")
    snapshot = pointer_path.parent / str(name)
    if digest(snapshot) != pointer["sha256"]:
        raise ValueError("downloaded snapshot SHA-256 mismatch")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="receipt-", dir=output.parent) as temp:
        staged = Path(temp) / "evidence"
        staged.mkdir()
        with ZipFile(snapshot) as archive:
            manifest = json.loads(archive.read("manifest.json"))
            if manifest["identity"] != pointer["identity"]:
                raise ValueError("snapshot identity mismatch")
            expected = set(manifest["files"]) | {"manifest.json"}
            if len(archive.namelist()) != len(expected) or set(archive.namelist()) != expected:
                raise ValueError("snapshot member inventory mismatch")
            for relative, entry in manifest["files"].items():
                safe_name(relative)
                with archive.open(relative) as handle:
                    checksum = hashlib.file_digest(handle, "sha256").hexdigest()
                if checksum != entry["sha256"] or archive.getinfo(relative).file_size != entry["size"]:
                    raise ValueError(f"downloaded member hash/size mismatch: {relative}")
                if (relative.startswith("evidence/")
                        and Path(relative).suffix in {".json", ".log", ".txt", ".xml"}
                        and archive.getinfo(relative).file_size < 2 * 1024**2):
                    target = staged / relative
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(archive.read(relative))
        shutil.copyfile(pointer_path, staged / "snapshot-pointer.json")
        shutil.copyfile(download / "latmove-output/session-status.json", staged / "session-status.json")
        for path in (download / "resume-request.json", download / "latmove-output/static-status.json",
                     download / "latmove-output/branch-tests.log",
                     download / "latmove-output/branch-tests.xml"):
            if path.exists():
                shutil.copyfile(path, staged / path.name)
        write_json(staged / "transfer-receipt.json", {
            "scope": "byte integrity of online evidence; no local model execution",
            "snapshot_sha256": pointer["sha256"], "verified_members": len(manifest["files"]),
            "files": {path.relative_to(staged).as_posix(): digest(path)
                      for path in sorted(staged.rglob("*")) if path.is_file()},
        })
        staged.rename(output)
    print(json.dumps({"output": str(output), "snapshot_sha256": pointer["sha256"],
                      "verified_members": len(manifest["files"])}))


def collect_directory(source, output, manifest_name):
    """Copy small already-computed hosted reports after checking declared bytes."""
    if output.exists():
        raise ValueError("receipt destination must be new")
    manifest = json.loads((source / manifest_name).read_text(encoding="utf-8"))
    if manifest_name == "viewer-receipt.json":
        manifest["files"] = {"stream-viewer.html": manifest["html_sha256"]}
    for relative, checksum in manifest["files"].items():
        safe_name(relative)
        if digest(source / relative) != checksum:
            raise ValueError(f"downloaded report hash mismatch: {relative}")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="report-receipt-", dir=output.parent) as temp:
        staged = Path(temp) / "evidence"
        staged.mkdir()
        for relative in (*manifest["files"], manifest_name):
            path = source / relative
            if path.suffix in {".json", ".log", ".txt", ".xml", ".md", ".csv", ".tex", ".bib", ".pdf", ".png", ".html"} and path.stat().st_size < 2 * 1024**2:
                target = staged / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, target)
        write_json(staged / "transfer-receipt.json", {
            "scope": "byte integrity of online reports; no local model or statistical execution",
            "source_manifest_sha256": digest(source / manifest_name),
            "verified_files": len(manifest["files"]),
            "files": {path.relative_to(staged).as_posix(): digest(path)
                      for path in sorted(staged.rglob("*")) if path.is_file()},
        })
        staged.rename(output)
    print(json.dumps({"output": str(output), "verified_files": len(manifest["files"])}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--kind", choices=["snapshot", "stream", "report", "viewer", "paper"], default="snapshot")
    args = parser.parse_args()
    if args.kind == "snapshot":
        collect(args.download, args.output)
    else:
        folder, manifest = {"stream": ("stream-output", "artifact-manifest.json"),
                            "report": ("flow-report", "report-manifest.json"),
                            "viewer": ("", "viewer-receipt.json"),
                            "paper": ("paper-output", "paper-receipt.json")}[args.kind]
        collect_directory(args.download / folder, args.output, manifest)

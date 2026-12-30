"""Hash-verified portable input and checkpoint archives; no cloud SDK dependency."""

import hashlib
import json
import os
import shutil
import stat
import tempfile
import time
from pathlib import Path, PurePosixPath
from zipfile import ZIP_DEFLATED, ZipFile


def digest(path):
    with Path(path).open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def safe_name(name):
    path = PurePosixPath(name)
    if (not name or path.is_absolute() or ".." in path.parts or ":" in name
            or "\\" in name or str(path) != name):
        raise ValueError(f"unsafe archive member: {name}")
    return path


def write_json(path, payload):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    staged = path.with_name(path.name + ".tmp")
    staged.write_text(json.dumps(payload, indent=2, allow_nan=False), encoding="utf-8")
    staged.replace(path)


def extract_checked(archive, destination, expected_sha256=None, limit_bytes=8 * 1024**3):
    """Extract a trusted hash-identified ZIP into a new directory, never overlay it."""
    archive, destination = Path(archive), Path(destination)
    if expected_sha256 and digest(archive) != expected_sha256:
        raise ValueError("archive SHA-256 mismatch")
    if destination.exists():
        raise ValueError("archive destination must be new")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(archive) as source:
        entries = source.infolist()
        names = []
        for entry in entries:
            # On Windows ZipInfo.filename can normalize a name before validation.
            # Check the archive's original spelling, not only the host's rendering.
            name = entry.orig_filename
            safe_name(name[:-1] if name.endswith("/") else name)
            if entry.filename != name:
                raise ValueError("unsafe archive member: noncanonical filename")
            if stat.S_ISLNK(entry.external_attr >> 16):
                raise ValueError("archive symlinks are unsupported")
            names.append(entry.filename)
        if len(set(names)) != len(names) or sum(e.file_size for e in entries) > limit_bytes:
            raise ValueError("duplicate archive members or oversized archive")
        with tempfile.TemporaryDirectory(prefix="extract-", dir=destination.parent) as temp:
            staged = Path(temp) / "contents"
            staged.mkdir()
            source.extractall(staged)
            staged.rename(destination)


def verify_files(root, manifest):
    root = Path(root)
    expected = manifest["files"]
    actual = {p.relative_to(root).as_posix() for p in root.rglob("*")
              if p.is_file() and p.relative_to(root).as_posix() != "manifest.json"}
    if actual != set(expected):
        raise ValueError("archive file inventory mismatch")
    for name, entry in expected.items():
        target = root.joinpath(*safe_name(name).parts)
        if target.stat().st_size != entry["size"] or digest(target) != entry["sha256"]:
            raise ValueError(f"archive member hash/size mismatch: {name}")


def snapshot(state_root, store, identity):
    """Copy atomic checkpoints, withhold mixed exports, publish the pointer last.

    Store may be a mounted Drive folder or the Kaggle output folder. Whether
    that folder survives provider termination is recorded by the caller.
    """
    state_root, store = Path(state_root), Path(store)
    store.mkdir(parents=True, exist_ok=True)
    latest = store / "latest.json"
    if latest.exists() and json.loads(latest.read_text())["identity"] != identity:
        raise ValueError("snapshot store belongs to another input identity")
    with tempfile.TemporaryDirectory(prefix="snapshot-") as temp:
        staged = Path(temp) / "state"
        staged.mkdir()
        files = {}
        markers = {}
        for root_name in ("cache", "evidence"):
            for path in sorted((state_root / root_name).rglob("*")):
                if not path.is_file() or path.is_symlink() or path.suffix == ".tmp":
                    continue
                name = path.relative_to(state_root).as_posix()
                target = staged.joinpath(*safe_name(name).parts)
                target.parent.mkdir(parents=True, exist_ok=True)
                # An open handle to an atomically replaced checkpoint is stable.
                with path.open("rb") as source, target.open("wb") as output:
                    shutil.copyfileobj(source, output)
                files[name] = {"size": target.stat().st_size, "sha256": digest(target)}
                if path.name == "complete.json":
                    markers[name] = json.loads(target.read_text())
        withheld = []
        for name, marker in markers.items():
            parent = PurePosixPath(name).parent
            hashes = marker.get("artifact_hashes", {})
            valid = bool(hashes)
            for relative, checksum in hashes.items():
                safe_name(relative)
                valid = valid and files.get(str(parent / relative), {}).get("sha256") == checksum
            if not valid:
                withheld.append(name)
                files.pop(name)
                (staged / name).unlink()
        manifest = {"format": "portable-flow-snapshot-v1", "identity": identity,
                    "created_unix": time.time(), "files": files,
                    "withheld_incomplete_markers": withheld}
        write_json(staged / "manifest.json", manifest)
        archive = Path(temp) / "state.zip"
        with ZipFile(archive, "w", ZIP_DEFLATED, compresslevel=1) as output:
            for path in sorted(staged.rglob("*")):
                if path.is_file():
                    output.write(path, path.relative_to(staged).as_posix())
        checksum = digest(archive)
        filename = f"snapshot-{time.time_ns()}-{checksum[:12]}.bin"
        partial = store / (filename + ".part")
        shutil.copyfile(archive, partial)
        if digest(partial) != checksum:
            raise ValueError("snapshot destination hash mismatch")
        partial.replace(store / filename)
        if digest(store / filename) != checksum:
            raise ValueError("published snapshot hash mismatch")
        pointer = {"format": "portable-flow-pointer-v1", "file": filename,
                   "sha256": checksum, "identity": identity,
                   "created_unix": manifest["created_unix"], "file_count": len(files)}
        write_json(store / (filename + ".json"), pointer)
        write_json(store / "latest.json", pointer)
        return pointer


def prune_snapshots(store, identity, keep=2):
    """Retain at least two verified generations; call only after successful commit.

    Invalid/unrecognized files are left for inspection, never silently removed.
    """
    if keep < 2:
        raise ValueError("retain at least two snapshot generations")
    store = Path(store)
    candidates = []
    for path in store.glob("snapshot-*.bin.json"):
        pointer = json.loads(path.read_text())
        if pointer.get("identity") != identity:
            continue
        name = safe_name(pointer["file"])
        if len(name.parts) != 1:
            raise ValueError("snapshot archive must be adjacent to its pointer")
        archive = store / str(name)
        if archive.is_file() and digest(archive) == pointer["sha256"]:
            candidates.append((pointer["created_unix"], path, archive))
    latest = json.loads((store / "latest.json").read_text())["file"]
    for _, path, archive in sorted(candidates, reverse=True)[keep:]:
        if archive.name != latest:
            archive.unlink()
            path.unlink()


def restore(pointer_path, destination, identity):
    pointer_path, destination = Path(pointer_path), Path(destination)
    pointer = json.loads(pointer_path.read_text())
    if pointer["format"] != "portable-flow-pointer-v1" or pointer["identity"] != identity:
        raise ValueError("snapshot identity mismatch")
    name = safe_name(pointer["file"])
    if len(name.parts) != 1:
        raise ValueError("snapshot archive must be adjacent to its pointer")
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        raise ValueError("restore destination must be new")
    with tempfile.TemporaryDirectory(prefix="restore-", dir=destination.parent) as temp:
        staged = Path(temp) / "state"
        extract_checked(pointer_path.parent / str(name), staged, pointer["sha256"])
        manifest = json.loads((staged / "manifest.json").read_text())
        if (manifest["format"] != "portable-flow-snapshot-v1"
                or manifest["identity"] != identity):
            raise ValueError("snapshot manifest identity mismatch")
        verify_files(staged, manifest)
        os.replace(staged, destination)
    return pointer

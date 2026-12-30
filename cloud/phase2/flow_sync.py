"""Publish coherent, hash-addressed flow snapshots; commit the pointer last."""

import argparse
import hashlib
import json
import tempfile
import time
from pathlib import Path, PurePosixPath


def digest(path):
    with Path(path).open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def safe_relative(value):
    path = PurePosixPath(value)
    if (not value or path.is_absolute() or ".." in path.parts
            or "\\" in value or ":" in value):
        raise ValueError("unsafe snapshot path")
    return path


def publish(client, bucket, prefix, roots, known=None):
    """Upload immutable file bytes, then a manifest, then the latest pointer.

    Opening an atomically replaced checkpoint retains its previous complete
    inode. A private copy binds each uploaded object's hash to those bytes.
    Incomplete/mixed run exports never acquire a complete marker in a snapshot.
    A failed upload leaves the preceding pointer intact.
    """
    known = set() if known is None else known
    files, markers = {}, {}
    for label, root in roots.items():
        safe_relative(label)
        root = Path(root)
        paths = [root] if root.is_file() else sorted(root.rglob("*"))
        for path in paths:
            if not path.is_file() or path.is_symlink() or path.suffix == ".tmp":
                continue
            relative = label if root.is_file() else f"{label}/{path.relative_to(root).as_posix()}"
            with tempfile.TemporaryFile() as copy:
                sha = hashlib.sha256()
                with path.open("rb") as source:
                    for chunk in iter(lambda: source.read(1024 * 1024), b""):
                        sha.update(chunk)
                        copy.write(chunk)
                size = copy.tell()
                checksum = sha.hexdigest()
                key = f"{prefix}/blobs/{checksum}"
                copy.seek(0)
                if path.name == "complete.json":
                    markers[relative] = json.load(copy)
                    copy.seek(0)
                if checksum not in known:
                    client.upload_fileobj(copy, bucket, key)
                    known.add(checksum)
                files[relative] = {"sha256": checksum, "size": size, "key": key}
    withheld = []
    for relative, marker in markers.items():
        parent = PurePosixPath(relative).parent
        matches = bool(marker.get("artifact_hashes"))
        for name, expected in marker.get("artifact_hashes", {}).items():
            safe_relative(name)
            actual = files.get(str(parent / name), {}).get("sha256")
            matches = matches and actual == expected
        if not matches:
            files.pop(relative)
            withheld.append(relative)
    manifest = {"format": "flow-snapshot-v1", "created_unix": time.time(),
                "files": files, "withheld_incomplete_markers": withheld}
    raw = json.dumps(manifest, sort_keys=True).encode()
    checksum = hashlib.sha256(raw).hexdigest()
    key = f"{prefix}/snapshots/{time.time_ns()}-{checksum}.json"
    client.put_object(Bucket=bucket, Key=key, Body=raw)
    pointer = {"manifest_key": key, "sha256": checksum, "created_unix": manifest["created_unix"],
               "file_count": len(files)}
    client.put_object(Bucket=bucket, Key=f"{prefix}/latest.json",
                      Body=json.dumps(pointer).encode())
    return pointer


def restore(client, bucket, prefix, destination):
    response = client.get_object(Bucket=bucket, Key=f"{prefix}/latest.json")
    pointer = json.loads(response["Body"].read())
    if not pointer["manifest_key"].startswith(f"{prefix}/snapshots/"):
        raise ValueError("snapshot manifest is outside the session prefix")
    raw = client.get_object(Bucket=bucket, Key=pointer["manifest_key"])["Body"].read()
    if hashlib.sha256(raw).hexdigest() != pointer["sha256"]:
        raise ValueError("snapshot manifest hash mismatch")
    manifest = json.loads(raw)
    if manifest["format"] != "flow-snapshot-v1":
        raise ValueError("unsupported snapshot")
    destination = Path(destination)
    if destination.exists() and any(destination.iterdir()):
        raise ValueError("restore destination must be empty")
    destination.mkdir(parents=True, exist_ok=True)
    for relative, entry in manifest["files"].items():
        relative = safe_relative(relative)
        if entry["key"] != f"{prefix}/blobs/{entry['sha256']}":
            raise ValueError("snapshot blob is outside the session prefix")
        target = destination.joinpath(*relative.parts)
        target.parent.mkdir(parents=True, exist_ok=True)
        staged = target.with_name(target.name + ".tmp")
        with staged.open("wb") as handle:
            client.download_fileobj(bucket, entry["key"], handle)
        if staged.stat().st_size != entry["size"] or digest(staged) != entry["sha256"]:
            raise ValueError("snapshot blob hash/size mismatch")
        staged.replace(target)
    return manifest


def main():
    import boto3

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["publish", "restore"])
    parser.add_argument("--bucket", required=True)
    parser.add_argument("--prefix", required=True)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--interval", type=int, default=0)
    args = parser.parse_args()
    client = boto3.client("s3")
    if args.action == "restore":
        restore(client, args.bucket, args.prefix, args.root)
        return
    known = set()
    while True:
        try:
            result = publish(client, args.bucket, args.prefix,
                {"evidence": args.root / "evidence", "cache": args.root / "cache",
                 "bootstrap.log": args.root / "bootstrap.log"}, known)
            print(json.dumps({"state": "synced", **result}), flush=True)
        except Exception as error:
            print(json.dumps({"state": "sync_failed", "error": str(error)}), flush=True)
            if not args.interval:
                raise
        if not args.interval:
            break
        time.sleep(args.interval)


if __name__ == "__main__":
    main()

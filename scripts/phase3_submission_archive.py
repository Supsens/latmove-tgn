"""Create or verify the mentor handoff; never change the sealed release or replace a differing ZIP."""

import argparse
import hashlib
import json
import os
import re
import shutil
import stat
import tempfile
from pathlib import Path
from zipfile import ZIP_STORED, ZipFile, ZipInfo

from scripts.phase3_handoff import PUBLISHED_MANIFEST, ROOT, digest

SUMS = "SHA256SUMS.txt"
INDEX = "results/RESULTS-MANIFEST.json"
START = ROOT / "packaging/phase3/START-FIRST.md"
RELEASE = ROOT / "delivery/phase3"
OUTPUT = ROOT / "delivery/Tracepoint-Complete-Submission.zip"
PUBLIC = {
    "Tracepoint-Windows-x64.zip", "Tracepoint-LaTeX-Source.zip",
    "Tracepoint-Synthetic-Replication.zip", "Tracepoint-Paper.pdf",
    "README.md", "Mentor-walkthrough.md", "Rebuild-Results.cmd",
    "paper-build-receipt.json", "pilot-verification.json", "spool-load-verification.json",
    "verification.json", "screenshots/case-review.png", "screenshots/operations.png",
}
SENSITIVE = re.compile(
    rb"-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----|"
    rb"(?:AKIA|ASIA)[0-9A-Z]{16}\b|gh[pousr]_[A-Za-z0-9]{32,}|github_pat_[A-Za-z0-9_]{50,}|"
    rb"sk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{32,}"
)


def regular(path):
    props = path.lstat()
    if stat.S_ISLNK(props.st_mode) or getattr(props, "st_file_attributes", 0) & 0x400:
        raise ValueError(f"Link or reparse point is not a release file: {path}")
    return props


def inputs(base):
    regular(base)
    actual = {}
    for path in base.rglob("*"):
        props = regular(path)
        if stat.S_ISDIR(props.st_mode):
            continue
        if not stat.S_ISREG(props.st_mode):
            raise ValueError(f"Non-regular release file: {path}")
        actual[path.relative_to(base).as_posix()] = path
    # The results pin is independent of SHA256SUMS (which indexes the entire release).
    if digest(actual[INDEX]) != PUBLISHED_MANIFEST:
        raise ValueError("Unexpected locked research manifest")
    results = json.loads(actual[INDEX].read_bytes())
    expected = PUBLIC | {INDEX} | {"results/" + k for k in results}
    if set(actual) != expected | {SUMS}:
        raise ValueError(f"Unexpected or missing release files: {sorted(set(actual) ^ (expected | {SUMS}))}")
    sums = {}
    for line in actual[SUMS].read_text(encoding="utf-8").splitlines():
        match = re.fullmatch(r"([0-9a-f]{64})  (.+)", line)
        if not match or match[2] not in expected or match[2] in sums:
            raise ValueError("Unknown, duplicate or malformed release checksum entry")
        sums[match[2]] = match[1]
    if set(sums) != expected or any(sums["results/" + k] != h for k, h in results.items()):
        raise ValueError("Missing release checksums or mismatch with locked research manifest")
    for name in expected:
        if digest(actual[name]) != sums[name]:
            raise ValueError("Release file differs from its checksum: " + name)
        if actual[name].suffix.lower() in {".csv", ".json", ".md", ".cmd", ".svg"}:
            if SENSITIVE.search(actual[name].read_bytes()):
                raise ValueError("Possible credential in public release text: " + name)
    sums[SUMS] = digest(actual[SUMS])
    regular(START)
    if SENSITIVE.search(START.read_bytes()):
        raise ValueError("Possible credential in public quick start")
    return {"START-FIRST.md": (START, digest(START)), **{
        "phase3/" + name: (path, sums[name]) for name, path in sorted(actual.items())
    }}


def readback(archive, entries):
    with ZipFile(archive) as z:
        if z.namelist() != list(entries):
            raise ValueError("Unexpected archive members or ordering")
        for name, (_, sha) in entries.items():
            with z.open(name) as member:
                if hashlib.file_digest(member, "sha256").hexdigest() != sha:
                    raise ValueError("Archived bytes differ: " + name)


def build(release, output, verify_only=False):
    base = release.absolute()
    target = output.absolute()
    if target.resolve().is_relative_to(base.resolve()):
        raise ValueError("Archive must be outside the release directory")
    entries = inputs(base)
    if os.path.lexists(target):
        regular(target)
    if verify_only:
        readback(target, entries)
        status = "verified"
    else:
        with tempfile.TemporaryDirectory(prefix=".handoff-", dir=target.parent) as folder:
            staged = Path(folder) / "new.zip"
            with ZipFile(staged, "x", compression=ZIP_STORED) as z:
                for name, (path, _) in entries.items():
                    # Fixed metadata and uncompressed members keep builds reproducible and
                    # stream the large, already-compressed offline application unchanged.
                    info = ZipInfo(name, (2026, 11, 25, 0, 0, 0))
                    info.create_system = 3
                    info.external_attr = (stat.S_IFREG | 0o644) << 16
                    info.file_size = path.stat().st_size
                    with path.open("rb") as src, z.open(info, "w") as member:
                        shutil.copyfileobj(src, member, length=1024 * 1024)
            readback(staged, entries)
            try:
                if os.name == "nt":
                    os.rename(staged, target)  # Windows rename cannot replace an existing file.
                else:
                    os.link(staged, target)  # atomic no-replace publication on POSIX
                status = "created"
            except FileExistsError:
                regular(target)
                if digest(staged) != digest(target):
                    raise ValueError("Existing archive differs; keep it and choose a new --out path") from None
                status = "unchanged"
    return {
        "archive": str(target), "status": status, "bytes": target.stat().st_size,
        "sha256": digest(target), "members": len(entries), "release_files": len(entries) - 1,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release", type=Path, default=RELEASE)
    parser.add_argument("--out", type=Path, default=OUTPUT)
    parser.add_argument("--verify-only", action="store_true", help="check every archived file against the sealed release")
    options = parser.parse_args()
    print(json.dumps(build(options.release, options.out, options.verify_only), indent=2))

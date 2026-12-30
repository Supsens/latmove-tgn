"""Assemble verified presentation files without including raw research or analyst data."""

import hashlib
import json
import os
import re
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def published_tables(results):
    manifest = results / "provenance.json"
    out = {"results/README.md": results / "README.md", "results/provenance.json": manifest}
    release = json.loads(manifest.read_bytes())
    tables = release["tables"]
    if not tables:
        raise ValueError("Missing comparison tables")
    for name, spec in tables.items():
        if not re.fullmatch(r"(?:[a-z0-9_-]+/)*[a-z0-9_-]+\.csv", name):
            raise ValueError("Unexpected public table path")
        source = results / name
        if (
            not source.resolve().is_relative_to(results.resolve())
            or digest(source) != spec["sha256"]
        ):
            raise ValueError(f"Public table fingerprint mismatch: {name}")
        out["results/" + name] = source
    for name, expected in release.get("figures", {}).items():
        if not re.fullmatch(r"figures/[a-z0-9_-]+\.svg", name):
            raise ValueError("Unexpected public figure path")
        source = results / name
        if not source.resolve().is_relative_to(results.resolve()) or digest(source) != expected:
            raise ValueError(f"Public figure fingerprint mismatch: {name}")
        out["results/" + name] = source
    return out


def pack(path, files):
    # Stage and reopen the entire file before publishing a replacement.
    with tempfile.TemporaryDirectory(dir=path.parent) as temp:
        stage = Path(temp) / "review.zip"
        with zipfile.ZipFile(stage, "w") as archive:
            for name, source in sorted(files.items()):
                item = zipfile.ZipInfo(name, date_time=(2026, 11, 24, 0, 0, 0))
                item.compress_type = zipfile.ZIP_DEFLATED
                item.create_system = 3
                item.external_attr = 0o100644 << 16
                archive.writestr(item, source.read_bytes())
        with zipfile.ZipFile(stage) as archive:
            if archive.testzip() or set(archive.namelist()) != set(files):
                raise ValueError("Mentor ZIP failed verification")
            for name, source in files.items():
                if hashlib.sha256(archive.read(name)).hexdigest() != digest(source):
                    raise ValueError(f"Archived bytes changed: {name}")
        os.replace(stage, path)


def main():
    delivery = ROOT / "delivery"
    paper = ROOT / "paper/final"
    prototype = delivery / "Tracepoint-Windows-x64.zip"
    receipt = delivery / "prototype-verification.json"
    if digest(prototype) != json.loads(receipt.read_bytes())["sha256"]:
        raise ValueError("Prototype differs from its validated release")
    files = published_tables(delivery / "results")
    for name in ("Tracepoint-Research-Paper.pdf", "Tracepoint-LaTeX-Source.zip"):
        files[name] = paper / name
    files.update(
        {
            "Journal-options.md": ROOT / "paper/phase2/JOURNAL-OPTIONS.md",
            "About-this-packet.md": ROOT / "packaging/research/ABOUT.md",
            "Prototype/Case-review.png": ROOT / "artifacts/tracepoint/case-desktop.png",
            "Prototype/Import-preview.png": ROOT / "artifacts/tracepoint/import-preview.png",
            "Prototype/Observed-path-desktop.png": ROOT / "artifacts/tracepoint/two-hop-desktop.png",
            "Prototype/Observed-path-mobile.png": ROOT / "artifacts/tracepoint/two-hop-mobile.png",
            "Prototype/verification.json": receipt,
        }
    )
    archive = delivery / "Research-Review.zip"
    pack(archive, files)
    artifacts = [
        prototype,
        archive,
        receipt,
        files["Tracepoint-Research-Paper.pdf"],
        files["Tracepoint-LaTeX-Source.zip"],
        files["results/provenance.json"],
    ]
    lines = [f"{digest(file)}  {file.relative_to(ROOT).as_posix()}\n" for file in artifacts]
    (delivery / "SHA256SUMS.txt").write_bytes("".join(lines).encode("utf-8"))
    print(f"Verified {len(files)} public packet members; {len(artifacts)} top-level hashes.")


if __name__ == "__main__":
    main()

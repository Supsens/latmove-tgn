"""Verify hashes and exercise passive pilot through an actual clean Windows extraction."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile

from scripts.build_offline_tracepoint import ROOT, application_files


def main(archive: Path, receipt: Path) -> None:
    if sys.platform != "win32":
        raise RuntimeError("Windows host required to start the packaged x64 executable")
    with tempfile.TemporaryDirectory(prefix="tracepoint-pilot-package-") as staging:
        extracted = Path(staging) / "clean"
        extracted.mkdir()
        with ZipFile(archive) as package:
            manifest = json.loads(package.read("RELEASE-MANIFEST.json"))
            files = manifest["sha256"]
            assert files.keys() == set(package.namelist()) - {"RELEASE-MANIFEST.json"}
            assert len(package.infolist()) == len(files) + 1
            for name, path in application_files(ROOT):
                assert hashlib.sha256(path.read_bytes()).hexdigest() == files[name], name
            for name, expected in files.items():
                path = Path(name)
                assert not path.is_absolute() and (extracted / path).resolve().is_relative_to(extracted)
                assert not name.endswith((".sqlite", ".sqlite3", ".env"))
                with package.open(name) as member:
                    assert hashlib.file_digest(member, "sha256").hexdigest() == expected, name
            package.extractall(extracted)
        env = dict(os.environ, TRACEPOINT_PILOT_VERIFY_PACKAGE=str(extracted),
                   PYTHONPATH="X:/intentionally-invalid-checkout-location")
        output = subprocess.check_output(["node", "scripts/verify_tracepoint_pilot.cjs"],
                                         cwd=ROOT, env=env, text=True, timeout=180)
        summary = json.loads(output)
        assert not (extracted / "runtime").exists(), "Pilot wrote into installation"
    with archive.open("rb") as handle:
        digest = hashlib.file_digest(handle, "sha256").hexdigest()
    payload = dict(artifact=archive.name, sha256=digest, bytes=archive.stat().st_size,
                   files_verified=len(files), os=platform.platform(), embedded_python=manifest["python"],
                   mode="private/passive; rule-only workspace; optional legacy model replay separate",
                   browser_qa=summary,
                   scope="synthetic walkthrough, not a sustained load benchmark or field study")
    receipt.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(payload, indent=2, sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, default=ROOT / "delivery/phase3/Tracepoint-Windows-x64.zip")
    parser.add_argument("--receipt", type=Path, default=ROOT / "delivery/phase3/pilot-verification.json")
    args = parser.parse_args()
    main(args.archive, args.receipt)

"""Package the score audit or a single-extraction offline research review kit."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile, ZipInfo


ROOT = Path(__file__).resolve().parents[1]
EDITION = ROOT / "delivery/review-edition"
TEMPLATES = ROOT / "packaging/review-edition"
AUDIT = "Tracepoint-Score-Audit.zip"
APP = "Tracepoint-Windows-x64.zip"
EVIDENCE = ("prefix_budgets.csv", "paired_prefix_diagnostics.csv", "replication_receipt.json")


def member(name, method=ZIP_DEFLATED):
    info = ZipInfo(name, (2026, 11, 28, 0, 0, 0))
    info.create_system = 0
    info.compress_type = method
    return info


def sha(path):
    with path.open("rb") as src:
        return hashlib.file_digest(src, "sha256").hexdigest()


def audit(inputs):
    names = [f"{s}-{kind}.csv" for s in range(2027, 2036) for kind in ("scores", "references")]
    sources = {"README.md": TEMPLATES / "Audit-README.md", "verify_scores.py": TEMPLATES / "verify_scores.py"}
    sources["__main__.py"] = TEMPLATES / "audit_entry.py"
    sources.update({n: EDITION / "evidence" / n for n in EVIDENCE})
    sources.update({"inputs/" + n: inputs / n for n in names})
    target = EDITION / AUDIT
    with TemporaryDirectory(dir=EDITION) as tmp:
        archive = Path(tmp) / AUDIT
        with ZipFile(archive, "x") as out:
            for name, path in sources.items():
                out.writestr(member(name), path.read_bytes())
        unpacked = Path(tmp) / "audit"
        with ZipFile(archive) as out:
            out.extractall(unpacked)
        subprocess.run([sys.executable, "-I", "verify_scores.py"], check=True, cwd=unpacked)
        subprocess.run([sys.executable, "-I", str(archive)], check=True)
        os.replace(archive, target)
    print(f"{target.name}  {sha(target)}")


def kit():
    app = EDITION / APP
    receipt = json.loads((EDITION / "workstation-verification.json").read_bytes())
    if receipt["status"] != "verified" or receipt["sha256"] != sha(app):
        raise ValueError("The standalone workstation has not been verified at this digest")
    names = ("README.md", "Tracepoint-Paper.pdf", "Tracepoint-LaTeX-Source.zip", AUDIT,
             "Review-Budget-Explorer.html", "workstation-verification.json", "evidence/README.md",
             *("evidence/" + n for n in EVIDENCE))
    target = EDITION.parent / "Tracepoint-Review-Edition.zip"
    with TemporaryDirectory(dir=target.parent) as tmp:
        staged = Path(tmp) / target.name
        with ZipFile(app) as workstation, ZipFile(staged, "x", compression=ZIP_DEFLATED) as out:
            for n in names:
                out.writestr(member(n, ZIP_STORED if n.endswith((".zip", ".pdf")) else ZIP_DEFLATED),
                             (EDITION / n).read_bytes())
            out.writestr(member("OPEN-TRACEPOINT.cmd"),
                         b'@echo off\r\ncall "%~dp0Workstation\\OPEN-TRACEPOINT.cmd" %*\r\nexit /b %errorlevel%\r\n')
            out.writestr(member("VERIFY-RESULTS.cmd"),
                         (TEMPLATES / "VERIFY-RESULTS.cmd").read_text(encoding="utf-8").replace("\n", "\r\n").encode())
            for entry in workstation.infolist():
                with workstation.open(entry) as src, out.open(member("Workstation/" + entry.filename), "w") as dest:
                    shutil.copyfileobj(src, dest)
        with ZipFile(staged) as out:
            manifest = json.loads(out.read("Workstation/RELEASE-MANIFEST.json"))["sha256"]
            for name in names:
                if hashlib.sha256(out.read(name)).hexdigest() != sha(EDITION / name):
                    raise ValueError(f"Changed in kit: {name}")
            for name, expected in manifest.items():
                with out.open("Workstation/" + name) as src:
                    if hashlib.file_digest(src, "sha256").hexdigest() != expected:
                        raise ValueError(f"Changed in kit: Workstation/{name}")
        os.replace(staged, target)
    print(f"{target.name}  {sha(target)}  ({target.stat().st_size:,} bytes)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    verify = commands.add_parser("audit")
    verify.add_argument("--inputs", type=Path, default=ROOT / ".build/review-edition-audit-inputs")
    commands.add_parser("kit")
    args = parser.parse_args()
    if args.command == "audit":
        audit(args.inputs)
    else:
        kit()

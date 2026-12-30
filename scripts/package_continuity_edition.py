"""Assemble the verified workstation, paper and study tables in a single-extraction kit."""
import hashlib
import json
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from zipfile import ZIP_STORED, ZipFile

from scripts.package_review_edition import member, sha


ROOT = Path(__file__).resolve().parents[1]
EDITION = ROOT/"delivery/continuity-edition"


def kit():
    app = EDITION/"Tracepoint-Windows-x64.zip"
    receipt = json.loads((EDITION/"workstation-verification.json").read_bytes())
    if receipt["status"] != "verified" or sha(app) != receipt["sha256"]:
        raise ValueError("Workstation digest differs from the verified executable archive")
    evidence = EDITION/"evidence"
    known = set()
    for receipt_name, key in (("lanl_receipt.json", "artifacts"), ("synthetic_receipt.json","output_sha256")):
        for name, expected in json.loads((evidence/receipt_name).read_bytes())[key].items():
            if Path(name).name != name or sha(evidence/name) != expected:
                raise ValueError(f"Quantitative artifact changed: {name}")
            known.add(name)
        known.add(receipt_name)
    known.update(("previous_misses.csv", "previous_queue_composition.csv", "portable_replay_parity.json"))
    edition_files = ["README.md", "Tracepoint-Paper.pdf", "Tracepoint-LaTeX-Source.zip", "Tracepoint-Study.html",
                     "workstation-verification.json", *("evidence/" + n for n in sorted(known))]
    documents = {name: EDITION / name for name in edition_files}
    plans = ROOT / "docs/superpowers/plans"
    documents["evidence/study-plan.md"] = plans / "2026-11-28-authentication-continuity.md"
    documents["evidence/fallback-plan.md"] = plans / "2026-11-28-authentication-continuity-sensitivity.md"
    target = EDITION.parent/"Tracepoint-Continuity-Edition.zip"
    with TemporaryDirectory(dir=target.parent) as tmp:
        build = Path(tmp)/target.name
        with ZipFile(app) as source, ZipFile(build,"x") as dest:
            app_files = json.loads(source.read("RELEASE-MANIFEST.json"))["sha256"]
            for info in source.infolist():
                with source.open(info) as src, dest.open(member(info.filename),"w") as dst:
                    shutil.copyfileobj(src,dst)
            for name, path in documents.items():
                if name in app_files:
                    raise ValueError(f"Duplicate release name: {name}")
                data=path.read_bytes()
                entry=member(name,ZIP_STORED) if name.endswith((".pdf",".zip")) else member(name)
                dest.writestr(entry,data)
        with ZipFile(build) as archived:
            for name,h in {**app_files, **{n: sha(path) for n, path in documents.items()}}.items():
                with archived.open(name) as src:
                    if hashlib.file_digest(src,"sha256").hexdigest()!=h:
                        raise ValueError(f"Changed release member: {name}")
            if archived.read("Tracepoint-Study.html") != archived.read("delivery/continuity-edition/Tracepoint-Study.html"):
                raise ValueError("Portable and standalone study pages differ")
        os.replace(build,target)
    print(f"{target.name}  {sha(target)}  ({target.stat().st_size:,} bytes)")


if __name__ == "__main__":
    kit()

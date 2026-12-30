"""Publish a verified hosted PDF and preserve the preceding local release bytes."""

import argparse
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from runtime.portable.artifacts import digest, write_json  # noqa: E402


def publish(evidence):
    receipt = json.loads((evidence / "paper-receipt.json").read_text(encoding="utf-8"))
    if receipt["status"] != "passed" or receipt["provider"] != "kaggle":
        raise ValueError("successful hosted paper receipt required")
    paper = ROOT / "paper/phase2"
    for name in ("main.pdf", "main.tex", "notebook-results.tex", "canonical-results.tex", "references.bib", "flow-comparison.tex"):
        if digest(evidence / name) != receipt["files"][name]:
            raise ValueError(f"hosted paper hash mismatch: {name}")
        if name not in ("main.pdf", "flow-comparison.tex") and digest(paper / name) != receipt["files"][name]:
            raise ValueError(f"current source differs from built source: {name}")
    previous_hash = digest(paper / "main.pdf")
    archive = paper / "releases" / ("previous-" + previous_hash[:12])
    archive.mkdir(parents=True, exist_ok=True)
    if (archive / "main.pdf").exists() and digest(archive / "main.pdf") != previous_hash:
        raise ValueError("previous-release archive collision")
    shutil.copyfile(paper / "main.pdf", archive / "main.pdf")
    if (paper / "paper-receipt.json").exists():
        shutil.copyfile(paper / "paper-receipt.json", archive / "paper-receipt.json")
    staged = paper / "main.pdf.tmp"
    shutil.copyfile(evidence / "main.pdf", staged)
    if digest(staged) != receipt["files"]["main.pdf"]:
        raise ValueError("PDF publication copy mismatch")
    staged.replace(paper / "main.pdf")
    shutil.copyfile(evidence / "flow-comparison.tex", paper / "flow-comparison.tex")
    write_json(paper / "paper-receipt.json", {
        "provider": "kaggle", "status": "passed", "kernel": receipt["kernel"],
        "evidence_directory": evidence.resolve().relative_to(ROOT).as_posix(),
        "hosted_receipt_sha256": digest(evidence / "paper-receipt.json"),
        "artifact_hashes": {name: receipt["files"][name] for name in (
            "main.pdf", "main.tex", "notebook-results.tex", "canonical-results.tex", "references.bib", "flow-comparison.tex")},
        "preceding_pdf_sha256": previous_hash,
        "preceding_release": archive.relative_to(ROOT).as_posix(),
        "scope": receipt["scope"],
    })
    print(json.dumps({"paper": "paper/phase2/main.pdf", "sha256": digest(paper / "main.pdf"),
                      "preceding_release": archive.relative_to(ROOT).as_posix()}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, required=True)
    args = parser.parse_args()
    publish(args.evidence)

"""Package manuscript text/verified receipts into a Kaggle-only PDF build notebook."""

import argparse
import base64
import hashlib
import io
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]


def prepare(output, kernel_id, flow_report):
    if output.exists():
        raise ValueError("paper task directory must be new")
    files = {}
    for name in ("main.tex", "references.bib", "canonical-results.tex", "notebook-results.tex"):
        files[name] = ROOT / "paper/phase2" / name
    for name in ("receipt.json", "artifact-manifest.json", "transfer-receipt.json"):
        files[f"evidence/stream-30min/{name}"] = (
            ROOT / "docs/phase2/evidence/notebook-20261115/stream-30min" / name)
    for name in ("summary.md", "operating-points.csv", "result-audit.json", "report-manifest.json",
                 "hybrid-minus-mean.json", "selection-audit.json"):
        files[f"evidence/flow-report/{name}"] = flow_report / name
    files["flow-comparison.tex"] = flow_report / "flow-comparison.tex"
    report_manifest = json.loads((flow_report / "report-manifest.json").read_text(encoding="utf-8"))
    if "merge-receipt.json" in report_manifest["files"]:
        files["evidence/flow-report/merge-receipt.json"] = flow_report / "merge-receipt.json"
    for name, checksum in report_manifest["files"].items():
        if hashlib.sha256((flow_report / name).read_bytes()).hexdigest() != checksum:
            raise ValueError(f"flow report byte verification failed: {name}")
    for name in ("research-protocol.md", "runtime-amendment-2026-11-15.md"):
        files[f"evidence/{name}"] = ROOT / "docs/phase2" / name
    stream = json.loads(files["evidence/stream-30min/receipt.json"].read_text(encoding="utf-8"))
    if stream["status"] != "passed" or stream["events"] != 18000 or not stream["full_30_minute_target"]:
        raise ValueError("full online streaming acceptance receipt is required")
    manifest = {name: hashlib.sha256(path.read_bytes()).hexdigest() for name, path in files.items()}
    memory = io.BytesIO()
    with ZipFile(memory, "w", ZIP_DEFLATED) as archive:
        for name, path in files.items():
            archive.write(path, name)
        archive.writestr("input-manifest.json", json.dumps(manifest, indent=2))
    encoded = base64.b64encode(memory.getvalue()).decode("ascii")
    checksum = hashlib.sha256(memory.getvalue()).hexdigest()
    sources = [
        "from pathlib import Path, PurePosixPath\n",
        "import os, platform, hashlib, json, zipfile, io, base64, subprocess, time\n",
        "assert platform.system() == 'Linux' and 'KAGGLE_KERNEL_RUN_TYPE' in os.environ\n",
        f"payload = base64.b64decode({encoded!r})\n",
        f"assert hashlib.sha256(payload).hexdigest() == {checksum!r}\n",
        "OUT = Path('/kaggle/working/paper-output')\n",
        "OUT.mkdir()\n",
        "with zipfile.ZipFile(io.BytesIO(payload)) as archive:\n",
        "    manifest = json.loads(archive.read('input-manifest.json'))\n",
        "    assert set(archive.namelist()) == set(manifest) | {'input-manifest.json'}\n",
        "    for name, expected in manifest.items():\n",
        "        relative = PurePosixPath(name)\n",
        "        assert not relative.is_absolute() and '..' not in relative.parts and ':' not in name and chr(92) not in name\n",
        "        content = archive.read(name)\n",
        "        assert hashlib.sha256(content).hexdigest() == expected\n",
        "        target = OUT / name\n",
        "        target.parent.mkdir(parents=True, exist_ok=True)\n",
        "        target.write_bytes(content)\n",
        "    (OUT / 'input-manifest.json').write_bytes(archive.read('input-manifest.json'))\n",
        "print({'verified_source_files': len(manifest), 'input_sha256': hashlib.sha256(payload).hexdigest()})\n",
    ]
    build = [
        "def run(command, log, seconds=600):\n",
        "    with (OUT / log).open('w') as handle:\n",
        "        subprocess.run(command, cwd=OUT, env=dict(os.environ, DEBIAN_FRONTEND='noninteractive'), stdout=handle, stderr=subprocess.STDOUT, check=True, timeout=seconds)\n",
        "run(['apt-get', 'update', '-qq'], 'apt-update.log')\n",
        "run(['apt-get', 'install', '-y', '-qq', '--no-install-recommends', 'texlive-xetex', 'texlive-publishers', 'texlive-fonts-recommended', 'fonts-texgyre', 'poppler-utils'], 'apt-install.log', 900)\n",
        "run(['dpkg-query', '-W', 'texlive-xetex', 'texlive-publishers', 'texlive-fonts-recommended', 'fonts-texgyre', 'poppler-utils'], 'document-environment.txt')\n",
        "run(['xelatex', '-interaction=nonstopmode', '-halt-on-error', 'main.tex'], 'compile1.log', 180)\n",
        "run(['bibtex', 'main'], 'bib.log', 180)\n",
        "run(['xelatex', '-interaction=nonstopmode', '-halt-on-error', 'main.tex'], 'compile2.log', 180)\n",
        "run(['xelatex', '-interaction=nonstopmode', '-halt-on-error', 'main.tex'], 'compile3.log', 180)\n",
        "run(['pdfinfo', 'main.pdf'], 'pdfinfo.txt', 60)\n",
        "run(['pdftotext', '-layout', 'main.pdf', 'extracted.txt'], 'text-extraction.log', 60)\n",
        "text = ' '.join((OUT / 'extracted.txt').read_text().split())\n",
        "assert all(value in text.casefold() for value in ('0.018521', '0.017118', 'portable notebook', '1.28', '2.99', '5.99', '0.016255', '0.011733', '0.023353', '0.022882', '0.631668'))\n",
        "flow_audit = json.loads((OUT / 'evidence/flow-report/result-audit.json').read_text())\n",
        "for row in flow_audit['verified_runs']:\n",
        "    if row['seed'] == 42:\n",
        "        assert format(row['average_precision'], '.6f') in text, 'Audited flow AP missing from PDF: ' + row['run_id']\n",
        "assert 'intervals include zero' in text\n",
        "run(['pdftoppm', '-scale-to', '1600', '-png', 'main.pdf', 'page'], 'render.log', 180)\n",
        "receipt = {'provider': 'kaggle', 'status': 'passed', 'input_sha256': hashlib.sha256(payload).hexdigest(), " + f"'kernel': {kernel_id!r}, " + "'scope': 'staged manuscript with audited seed-42 flow comparison and separately attributed engineering evidence; five-seed and held-out efficacy pending', 'checks': ['three XeLaTeX passes plus BibTeX', 'source/evidence SHA-256', 'canonical, flow comparison and notebook timing PDF text', 'PDF pages rendered online'], 'files': {path.relative_to(OUT).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest() for path in sorted(OUT.rglob('*')) if path.is_file()}}\n",
        "(OUT / 'paper-receipt.json').write_text(json.dumps(receipt, indent=2))\n",
        "print(json.dumps(receipt, indent=2))\n",
    ]
    notebook = {"nbformat": 4, "nbformat_minor": 5, "metadata": {
        "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"}},
        "cells": [{"cell_type": "markdown", "metadata": {}, "id": "scope", "source": [
            "# Hosted manuscript build\n",
            "Compile the staged manuscript and render previews on Kaggle. Historical cloud results "
            "and new notebook generated-load results remain separately attributed. This notebook "
            "does not run model training. Document dependency versions are recorded.\n"]},
            {"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [],
             "id": "inputs", "source": sources},
            {"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [],
             "id": "compile", "source": build}]}
    metadata = {"id": kernel_id, "title": kernel_id.split("/")[1].replace("-", " ").title(),
                "code_file": "paper_build.ipynb", "language": "python", "kernel_type": "notebook",
                "is_private": True, "enable_gpu": False, "enable_internet": True,
                "dataset_sources": [], "kernel_sources": [], "competition_sources": [],
                "model_sources": []}
    output.mkdir(parents=True)
    for name, value in (("paper_build.ipynb", notebook), ("kernel-metadata.json", metadata),
                        ("source-receipt.json", {"sha256": checksum, "files": manifest})):
        (output / name).write_text(json.dumps(value, indent=2), encoding="utf-8")
    print(json.dumps({"task": str(output), "kernel": kernel_id, "source_sha256": checksum}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--kernel-id", required=True)
    parser.add_argument("--flow-report", type=Path, required=True)
    args = parser.parse_args()
    prepare(args.output, args.kernel_id, args.flow_report)

"""Package lightweight source/branch-integrity checks for hosted execution."""

import argparse
import base64
import hashlib
import io
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]


def prepare(output, notebook_task, kernel_id, suite="branches"):
    if output.exists():
        raise ValueError("check task destination must be new")
    if suite not in ("branches", "selections", "paper"):
        raise ValueError("check suite must be branches, selections or paper")
    names = ["runtime/__init__.py", "runtime/portable/__init__.py",
             "runtime/portable/artifacts.py", "runtime/portable/merge_flow.py",
             "runtime/portable/report_flow.py", "scripts/package_flow_branches.py",
             "scripts/prepare_portable_notebook.py", "scripts/prepare_notebook_paper.py",
              "scripts/publish_notebook_paper.py", "tests/phase2/test_flow_branches.py"]
    test_name = "tests/phase2/test_flow_branches.py"
    scope = "source syntax, generated notebook syntax, fatal lint and branch-integrity tests; no research/model execution"
    if suite == "selections":
        test_name = "tests/phase2/test_notebook_selections.py"
        names = ["scripts/prepare_portable_notebook.py", test_name]
        scope = "standalone generator syntax, generated notebook syntax, fatal lint and frozen-selection integrity tests; no research/model execution"
    if suite == "paper":
        test_name = "tests/phase2/test_notebook_paper.py"
        names = ["scripts/prepare_notebook_paper.py", test_name]
        scope = "standalone paper packaging integrity, optional merge provenance, source/generated-notebook syntax and fatal lint; no research/model execution"
    files = {name: (ROOT / name).read_bytes() for name in names}
    notebook_name = "paper_build.ipynb" if suite == "paper" else "kaggle_flow_resume.ipynb"
    files["prepared-notebook.ipynb"] = (notebook_task / notebook_name).read_bytes()
    manifest = {name: hashlib.sha256(content).hexdigest() for name, content in files.items()}
    buffer = io.BytesIO()
    with ZipFile(buffer, "w", ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
    source = [
        "from pathlib import Path\n",
        "import ast, base64, hashlib, io, json, os, platform, subprocess, sys, zipfile\n",
        "assert platform.system() == 'Linux' and 'KAGGLE_KERNEL_RUN_TYPE' in os.environ\n",
        f"payload = base64.b64decode({encoded!r})\n",
        f"assert hashlib.sha256(payload).hexdigest() == {hashlib.sha256(buffer.getvalue()).hexdigest()!r}\n",
        f"manifest = {manifest!r}\n",
        "ROOT = Path('/kaggle/working/source-checks')\n",
        "ROOT.mkdir()\n",
        "with zipfile.ZipFile(io.BytesIO(payload)) as archive:\n",
        "    assert set(archive.namelist()) == set(manifest)\n",
        "    for name, checksum in manifest.items():\n",
        "        content = archive.read(name)\n",
        "        assert hashlib.sha256(content).hexdigest() == checksum\n",
        "        path = ROOT / name\n",
        "        path.parent.mkdir(parents=True, exist_ok=True)\n",
        "        path.write_bytes(content)\n",
        "for path in ROOT.rglob('*.py'):\n",
        "    ast.parse(path.read_text(), filename=str(path))\n",
        "notebook = json.loads((ROOT / 'prepared-notebook.ipynb').read_text())\n",
        "for cell in notebook['cells']:\n",
        "    if cell['cell_type'] == 'code':\n",
        "        ast.parse(''.join(cell['source']), filename=cell['id'])\n",
        "env = dict(os.environ, PYTHONPATH=str(ROOT))\n",
        "subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', '--target', '/tmp/branch-check-deps', 'pytest==9.2.0', 'ruff==0.16.2'], check=True, timeout=180)\n",
        "env['PYTHONPATH'] = str(ROOT) + ':/tmp/branch-check-deps'\n",
        "with (ROOT / 'lint.log').open('w') as handle:\n",
        "    subprocess.run([sys.executable, '-m', 'ruff', 'check', '--select', 'E9,F63,F7,F82', str(ROOT)], env=env, stdout=handle, stderr=subprocess.STDOUT, check=True, timeout=60)\n",
        "with (ROOT / 'pytest.log').open('w') as handle:\n",
        f"    subprocess.run([sys.executable, '-m', 'pytest', '-c', '/dev/null', '--noconftest', str(ROOT / {test_name!r}), '-q', '--junitxml', str(ROOT / 'pytest.xml')], env=env, stdout=handle, stderr=subprocess.STDOUT, check=True, timeout=120)\n",
        f"receipt = {{'provider': 'kaggle', 'status': 'passed', 'scope': {scope!r}, 'source_files': manifest, 'files': {{path.relative_to(ROOT).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest() for path in ROOT.rglob('*') if path.is_file() and '__pycache__' not in path.parts and path.suffix != '.pyc'}}}}\n",
        "(ROOT / 'checks-receipt.json').write_text(json.dumps(receipt, indent=2))\n",
        "print((ROOT / 'pytest.log').read_text())\n",
        "print(json.dumps(receipt, indent=2))\n",
    ]
    notebook = {"nbformat": 4, "nbformat_minor": 5, "metadata": {
        "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"}},
        "cells": [{"cell_type": "code", "metadata": {}, "execution_count": None,
                   "outputs": [], "id": "source-checks", "source": source}]}
    metadata = {"id": kernel_id, "title": kernel_id.split("/")[1].replace("-", " ").title(),
                "code_file": "checks.ipynb", "language": "python", "kernel_type": "notebook",
                "is_private": True, "enable_gpu": False, "enable_internet": True,
                "dataset_sources": [], "kernel_sources": [], "competition_sources": [], "model_sources": []}
    output.mkdir(parents=True)
    for name, value in (("checks.ipynb", notebook), ("kernel-metadata.json", metadata)):
        (output / name).write_text(json.dumps(value, indent=2), encoding="utf-8")
    print(json.dumps({"task": str(output), "kernel": kernel_id, "files": len(files)}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--notebook-task", type=Path, required=True)
    parser.add_argument("--kernel-id", required=True)
    parser.add_argument("--suite", choices=["branches", "selections", "paper"], default="branches")
    args = parser.parse_args()
    prepare(args.output, args.notebook_task, args.kernel_id, args.suite)

"""Package a private CPU Kaggle notebook from this experiment's frozen runner."""

import argparse
import base64
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
FULL = "supsen/latmove-logistic-lanl-s42-20261124"
MATCHED = "supsen/latmove-kev-matched-logistic-20261124"
SUPPORT = "supsen/latmove-kev-logistic-pilot-inputs-20261124"
SUPPORT_FILES = (
    "results_tgn_jev_study/kev_label_proxy/train.jsonl",
    "results_tgn_jev_study/kev_label_proxy/validation.jsonl",
    "results_tgn_jev_study/kev_label_proxy/logistic_validation.parquet",
    "results_tgn_jev_study/kev_label_proxy/receipt.json",
    "results_tgn_jev_study/xgb_tgn_fixed/test_predictions.parquet",
    "scripts/prepare_kev_label_pilot.py",
)
PIP = '''
import subprocess, sys
subprocess.run([sys.executable, '-m', 'pip', 'install', '--quiet',
                'numpy==2.4.6', 'scipy==1.17.1', 'scikit-learn==1.9.0',
                'polars==1.43.2', 'threadpoolctl==3.6.0'], check=True)
'''
INIT = '''
from pathlib import Path
import base64, hashlib, json, os, platform, subprocess, sys, time
mounted, working = Path('/kaggle/input'), Path('/kaggle/working')
assert mounted.is_dir() and working.is_dir() and platform.system() == 'Linux'
rundir = Path('/tmp/lanl-logistic-runner')
rundir.mkdir()
started = time.time()
def find_input(filename, expected):
    candidates = []
    for path in mounted.rglob(filename):
        with path.open('rb') as file:
            if hashlib.file_digest(file, 'sha256').hexdigest() == expected:
                candidates.append(path)
    assert len(candidates) == 1, (filename, [str(p) for p in mounted.rglob(filename)])
    return candidates[0]
def stage(name, encoded):
    target = rundir / name
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open('xb') as file:
        file.write(base64.b64decode(encoded))
    return target
'''


def encoded(path):
    return base64.b64encode(path.read_bytes()).decode("ascii")


def cell(code, kind="code"):
    obj = {"cell_type": kind, "metadata": {}, "source": code.strip().splitlines(keepends=True)}
    return {**obj, "execution_count": None, "outputs": []} if kind == "code" else obj


def package_support(output):
    output.mkdir(parents=True, exist_ok=True)
    with ZipFile(output / "kev-matched-support.bin", "x", compression=ZIP_DEFLATED) as archive:
        for name in SUPPORT_FILES:
            archive.write(ROOT / name, arcname=name)
    metadata = {
        "id": SUPPORT,
        "title": "Latmove KEV Logistic Pilot Inputs 20261124",
        "licenses": [{"name": "other"}],
        "description": "Private, allowlisted derived project fixtures for the matched logistic reproducibility check.",
    }
    with (output / "dataset-metadata.json").open("x", encoding="utf-8") as file:
        json.dump(metadata, file, indent=2)
        file.write("\n")


def build(output, matched):
    if matched:
        arm, title = MATCHED, "Latmove KEV Matched Logistic 20261124"
        deps = ["supsen/latmove-flow-inputs-20261115/3", SUPPORT + "/1"]
        runner = ROOT / "results_tgn_jev_study/kev_matched_logistic/run_matched_logistic.py"
        code = f"runner = stage({runner.name!r}, {encoded(runner)!r})\n" + '''
inputs = find_input('portable-flow-inputs.bin',
                    '7ff3e790787144889eb1e8e291fed4ee525e24c04dfc4be9f0fdc7fb84300f08')
datasets = rundir / 'artifacts/portable/flow-20261115-v3/dataset'
datasets.mkdir(parents=True)
(datasets / inputs.name).symlink_to(inputs)
pilot_files = find_input('kev-matched-support.bin', SUPPORT_SHA)
from zipfile import ZipFile
allowed = {
    'results_tgn_jev_study/kev_label_proxy/train.jsonl',
    'results_tgn_jev_study/kev_label_proxy/validation.jsonl',
    'results_tgn_jev_study/kev_label_proxy/logistic_validation.parquet',
    'results_tgn_jev_study/kev_label_proxy/receipt.json',
    'results_tgn_jev_study/xgb_tgn_fixed/test_predictions.parquet',
    'scripts/prepare_kev_label_pilot.py',
}
with ZipFile(pilot_files) as support:
    assert len(support.namelist()) == len(allowed) and set(support.namelist()) == allowed
    support.extractall(rundir)
command = [sys.executable, str(runner), '--root', str(rundir), '--output', str(working), '--online-v3']
'''
        from hashlib import file_digest

        with (HERE / "kaggle_matched_support_v1/kev-matched-support.bin").open("rb") as file:
            code = f"SUPPORT_SHA = {file_digest(file, 'sha256').hexdigest()!r}\n" + code
    else:
        arm, title = FULL, "Latmove Logistic LANL S42 20261124"
        deps = ["supsen/latmove-flow-inputs-20261115/3", "supsen/latmove-flow-branches-20261121/5"]
        runner = HERE / "run_logistic_lanl_detection.py"
        code = f"runner = stage({runner.name!r}, {encoded(runner)!r})\n"
        code += f"protocol = stage('PROTOCOL.md', {encoded(HERE / 'PROTOCOL.md')!r})\n"
        code += '''
inputs = find_input('portable-flow-inputs.bin',
                    '7ff3e790787144889eb1e8e291fed4ee525e24c04dfc4be9f0fdc7fb84300f08')
snapshot = find_input('snapshot-1795509142957390585-c0960f36accd.bin',
                      'c0960f36accd214ff0df33b3c42d37fcaeb500b5392528e222dc365c79e5a86b')
command = [sys.executable, str(runner), '--input', str(inputs), '--snapshot', str(snapshot),
           '--protocol', str(protocol), '--output', str(working)]
'''

    finish = f"kernel = {arm!r}\nattached = {deps!r}\n" + '''
override = dict(os.environ, KAGGLE_KERNEL_RUN_TYPE=os.environ.get('KAGGLE_KERNEL_RUN_TYPE', 'Batch'),
                OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1', MKL_NUM_THREADS='1')
subprocess.run(command, check=True, env=override)
report = {
    'provider': 'Kaggle', 'kernel': kernel, 'configured_accelerator': 'None (CPU)',
    'attached_private_dataset_versions': attached, 'input_mount': str(inputs),
    'worker_platform': platform.platform(), 'python_version': platform.python_version(),
    'kernel_run_type': override['KAGGLE_KERNEL_RUN_TYPE'], 'elapsed_seconds': time.time() - started,
    'summary_sha256': hashlib.sha256((working / 'summary.json').read_bytes()).hexdigest(),
}
with (working / 'kaggle_run_receipt.json').open('x', encoding='utf-8') as file:
    file.write(json.dumps(report, indent=2) + '\\n')
print(json.dumps(report, indent=2))
'''
    output.mkdir(parents=True, exist_ok=True)
    metadata = {
        "id": arm, "title": title, "code_file": "run.ipynb", "language": "python",
        "kernel_type": "notebook", "is_private": True, "enable_gpu": False,
        "enable_internet": True, "dataset_sources": deps, "competition_sources": [],
        "kernel_sources": [], "model_sources": [],
    }
    notebook = {
        "nbformat": 4, "nbformat_minor": 4,
        "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"}},
        "cells": [cell(f"# {title}\n\nOne private CPU fit on the pinned November LANL flow benchmark.", "markdown"),
                  cell(PIP), cell(INIT + "\n" + code + "\n" + finish)],
    }
    for name, content in (("kernel-metadata.json", metadata), ("run.ipynb", notebook)):
        with (output / name).open("x", encoding="utf-8") as file:
            json.dump(content, file, indent=2)
            file.write("\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--matched", action="store_true")
    mode.add_argument("--support", action="store_true")
    args = parser.parse_args()
    if args.support:
        package_support(args.output)
    else:
        build(args.output, args.matched)

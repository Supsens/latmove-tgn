"""Build private CPU Kaggle notebooks that mount the normalized dataset and frozen source."""

import argparse
import base64
import json
from pathlib import Path

from run_external_arms import DATASET_SHA, SOURCE_SHA, STAGES

HERE = Path(__file__).resolve().parent
PREP = "supsen/latmove-synthetic-auth-prep-20261124/1"
INPUT = "supsen/latmove-flow-inputs-20261115/3"
SUPPORT = "supsen/latmove-kev-logistic-pilot-inputs-20261124/1"

PIP = '''
import subprocess, sys
subprocess.run([sys.executable, '-m', 'pip', 'install', '--quiet',
                'numpy==2.4.6', 'scipy==1.17.1', 'scikit-learn==1.9.0',
                'polars==1.43.2', 'threadpoolctl==3.6.0', 'xgboost==3.2.0',
                'torch-geometric==2.8.0.post1'], check=True)
'''
BODY = '''
import base64, hashlib, io, json, os, platform, subprocess, sys, time
from pathlib import Path, PurePosixPath
from zipfile import ZipFile

work, mounted = Path('/kaggle/working'), Path('/kaggle/input')
assert platform.system() == 'Linux' and work.is_dir() and mounted.is_dir()
tmp = Path('/tmp/external-auth-arms')
tmp.mkdir()
started = time.time()
def sha(path):
    with path.open('rb') as file:
        return hashlib.file_digest(file, 'sha256').hexdigest()
def stage_script(name, body):
    target = tmp / name
    with target.open('xb') as handle:
        handle.write(base64.b64decode(body))
    return target

prep = []
for candidate in mounted.rglob('manifest.json'):
    if candidate.parent.name == 'synthetic-auth':
        ident = json.loads(candidate.read_bytes())
        if ident.get('dataset_hash') == DATASET_SHA:
            prep.append(candidate.parent)
assert len(prep) == 1, (prep, [str(path) for path in mounted.rglob('manifest.json')])
prepared = prep[0]

portable_sha = '7ff3e790787144889eb1e8e291fed4ee525e24c04dfc4be9f0fdc7fb84300f08'
inputs = [path for path in mounted.rglob('portable-flow-inputs.bin') if sha(path) == portable_sha]
assert len(inputs) == 1, inputs
with ZipFile(inputs[0]) as archive:
    source = archive.read('training-source.zip')
assert hashlib.sha256(source).hexdigest() == SOURCE_SHA
with ZipFile(io.BytesIO(source)) as pinned:
    members = [n for n in pinned.namelist() if n.startswith('src/latmove_tgn/')]
    assert members and len(set(members)) == len(members)
    for name in members:
        assert '..' not in PurePosixPath(name).parts and chr(92) not in name and ':' not in name
    pinned.extractall(tmp, members)

output = work / 'arms'
env = dict(os.environ, KAGGLE_KERNEL_RUN_TYPE='Batch', CUDA_VISIBLE_DEVICES='',
           OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1', MKL_NUM_THREADS='1',
           PYTHONPATH=str(tmp / 'src'), STAR_TGN_DEADLINE=str(started + 10_000))
runner = stage_script('run_external_arms.py', RUNNER)
subprocess.run([sys.executable, str(runner), '--dataset', str(prepared), '--output', str(output),
                '--work', str(tmp / 'checkpoints'), '--stage', STAGE], check=True, env=env)
transfer_exit_code = None
if TRANSFER is not None:
    transfer = stage_script('frozen_lr.py', TRANSFER)
    transfer_run = subprocess.run([sys.executable, str(transfer), '--splits', str(prepared),
                                   '--output', str(output / 'logistic_frozen_lanl')], env=env)
    transfer_exit_code = transfer_run.returncode

receipt = {'provider': 'Kaggle', 'kernel': KERNEL, 'stage': STAGE, 'Linux': platform.platform(),
           'python': platform.python_version(), 'device': 'CPU', 'elapsed_seconds': time.time()-started,
           'prepared_dataset_path': str(prepared), 'dataset_hash': DATASET_SHA,
           'prepared_manifest_sha256': sha(prepared / 'manifest.json'),
           'pinned_source_sha256': SOURCE_SHA, 'runner_sha256': sha(runner),
           'stage_complete_sha256': sha(output / 'stage_complete.json'),
           'transfer_exit_code': transfer_exit_code}
with (work / 'kaggle_run_receipt.json').open('x', encoding='utf-8') as handle:
    handle.write(json.dumps(receipt, indent=2) + '\\n')
print(json.dumps(receipt, indent=2), flush=True)
'''


def encoded(path):
    return base64.b64encode(path.read_bytes()).decode("ascii")


def cell(body, kind="code"):
    value = {"cell_type": kind, "metadata": {}, "source": body.strip().splitlines(keepends=True)}
    return {**value, "execution_count": None, "outputs": []} if kind == "code" else value


def build(stage, output):
    title = f"Latmove Synthetic Auth {stage.title()} 20261124"
    slug = f"supsen/latmove-synthetic-auth-{stage}-20261124"
    datasets = [INPUT]
    transfer = None
    if stage == "classical":
        transfer = encoded(HERE.parent / "transfer" / "frozen_lr.py")
        datasets.append(SUPPORT)
    settings = {
        "DATASET_SHA": DATASET_SHA, "SOURCE_SHA": SOURCE_SHA, "KERNEL": slug, "STAGE": stage,
        "RUNNER": encoded(HERE / "run_external_arms.py"), "TRANSFER": transfer,
    }
    code = "\n".join(f"{key} = {value!r}" for key, value in settings.items()) + "\n" + BODY
    compile(PIP, f"{slug}:dependencies", "exec")
    compile(code, f"{slug}:body", "exec")
    metadata = {
        "id": slug, "title": title, "code_file": "run.ipynb", "language": "python",
        "kernel_type": "notebook", "is_private": True, "enable_gpu": False, "enable_internet": True,
        "dataset_sources": datasets, "kernel_sources": [PREP], "competition_sources": [], "model_sources": [],
    }
    notebook = {
        "nbformat": 4, "nbformat_minor": 4,
        "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"}},
        "cells": [cell(f"# {title}\n\nPrivate CPU benchmark on a fixed synthetic cohort.", "markdown"),
                  cell(PIP), cell(code)],
    }
    output.mkdir(parents=True, exist_ok=True)
    for name, payload in (("kernel-metadata.json", metadata), ("run.ipynb", notebook)):
        with (output / name).open("x", encoding="utf-8") as handle:
            handle.write(json.dumps(payload, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", choices=STAGES, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    build(args.stage, args.output)

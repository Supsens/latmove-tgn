"""Build the private Kaggle/Colab notebook without copying the dataset into it."""

import base64
import argparse
from io import BytesIO
import hashlib
import json
import zipfile

import polars as pl
import run_replay as replay


KERNEL = "supsen/latmove-kev-lanl-frozen-replay-20261124"
TITLE = "Latmove Kev LANL Frozen Replay 20261124"
KAGGLE_SOURCE = "supsen/latmove-flow-inputs-20261115/3"
SUPPORT_SLUG = "supsen/latmove-kev-frozen-bundle-20261124"
SUPPORT_FILE = "kev-frozen-weights-and-code.bin"


def queue_roster(frames, ref):
    replay.verify(replay.ARCHIVE, "controls_archive")
    with zipfile.ZipFile(replay.ARCHIVE) as z:
        val = z.read(replay.VAL_MEMBER)
    if hashlib.sha256(val).hexdigest() != replay.PINS["controls_validation_member"]:
        raise ValueError("validation scores do not match source digest")
    v = pl.read_parquet(BytesIO(val), columns=[*replay.KEYS, "anomaly_score"])
    t = ref.select(*replay.KEYS, pl.col("xgboost_score").alias("anomaly_score"))
    roster = {}
    for split, s, n in (("validation", v, 100), ("test", t, 152)):
        if not s.select(replay.KEYS).equals(frames[split].select(replay.KEYS)):
            raise ValueError("XGBoost score ID/timestamp order mismatch")
        idx = replay.queue_indices(s["anomaly_score"], replay.XGB_THRESHOLD)
        if len(idx) != n:
            raise ValueError(f"unexpected queue size for {split}")
        roster[split] = s[idx].select(replay.KEYS).rows()
    return roster


def main(thin, accelerator, t4):
    frames, overlaps, ref = replay.audited_inputs()
    replay.load_panel(frames["test"])
    replay.verify(replay.FIT / "tuned_pointer_head.safetensors")
    queue = queue_roster(frames, ref)
    payload = BytesIO()
    with zipfile.ZipFile(payload, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for path, name in (
            (replay.HERE / "cloud_replay.py", "cloud_replay.py"),
            (replay.HERE / "cloud_protocol.md", "cloud_protocol.md"),
            (replay.HERE / "run_replay.py", "run_replay.py"),
            (replay.STUDY / "run_kev_pointer_pilot.py", "run_kev_pointer_pilot.py"),
            (replay.FIT / "tuned_pointer_head.safetensors", "tuned_pointer_head.safetensors"),
            (replay.HERE / "panel/selection.parquet", "panel_selection.parquet"),
        ):
            z.write(path, arcname=name)
        z.writestr("queue_keys.json", json.dumps({**queue, "gate": replay.XGB_THRESHOLD,
                   "membership_uses_labels": False, "training_overlap_audit": overlaps,
                   "source_members_sha256": {"validation": replay.PINS["controls_validation_member"],
                       "test": replay.PINS["test_predictions.parquet"]}}, separators=(",", ":")))
    packed = payload.getvalue()
    sha = hashlib.sha256(packed).hexdigest()
    encoded = base64.b64encode(packed).decode("ascii")
    setup = '''import base64, hashlib, os, subprocess, sys, zipfile
from io import BytesIO
from pathlib import Path

KAGGLE = Path('/kaggle/input').is_dir()
INPUT = Path('/kaggle/input' if KAGGLE else '/content')
WORK = Path('/tmp/kev-private-replay')
OUT = Path('/kaggle/working/kev_replay' if KAGGLE else '/content/kev_replay_outputs')
WORK.mkdir(parents=True, exist_ok=False)
os.environ['HF_HUB_DISABLE_TELEMETRY'] = '1'
os.environ['HF_HUB_DISABLE_XET'] = '1'
import torch
if not torch.cuda.is_available() or (not torch.cuda.is_bf16_supported(including_emulation=False) and os.environ.get('KEV_ALLOW_FP16') != '1'):
    raise RuntimeError(f'Native BF16 GPU required for this frozen replay; observed: {[torch.cuda.get_device_name(i) for i in range(torch.cuda.device_count())]}')
print('Allocated GPU:', torch.cuda.get_device_name(), torch.cuda.get_device_capability(), flush=True)
if not any(INPUT.rglob('portable-flow-inputs.bin')):
    raise RuntimeError('Attach the private canonical portable-flow-inputs.bin to this runtime first.')
subprocess.run([sys.executable, '-m', 'pip', 'install', '--quiet', 'transformers==5.17.0', 'tokenizers==0.23.2', 'safetensors==0.8.0', 'huggingface-hub==1.32.0', 'polars==1.43.2', 'numpy==2.4.6', 'scikit-learn==1.9.0'], check=True)
subprocess.run([sys.executable, '-m', 'pip', 'install', '--quiet', '--no-deps', 'peft==0.21.0', 'accelerate==1.15.0'], check=True)
src = WORK / 'upstream'
subprocess.run(['git', 'clone', '--quiet', '--depth', '1', '--branch', 'kev-1.0', 'https://github.com/jaredpalmer/kev.git', str(src)], check=True)
assert subprocess.check_output(['git','-C',str(src),'rev-parse','HEAD'], text=True).strip() == '6b719c3c3f367295f6ef336f4f751cf5ff970abc'
'''
    if t4:
        setup = setup.replace("import torch\n", "os.environ['KEV_ALLOW_FP16'] = '1'\nimport torch\n")
    source = f'''support = [p for p in INPUT.rglob({SUPPORT_FILE!r}) if hashlib.sha256(p.read_bytes()).hexdigest() == {sha!r}]\nassert len(support) == 1, 'Verified private support bundle not found'\npayload = support[0].read_bytes()\n''' if thin else f"payload = base64.b64decode({encoded!r}, validate=True)\n"
    extract = source + f'''assert hashlib.sha256(payload).hexdigest() == {sha!r}\nwith zipfile.ZipFile(BytesIO(payload)) as archive:\n    assert set(archive.namelist()) == {{'cloud_replay.py','cloud_protocol.md','run_replay.py','run_kev_pointer_pilot.py','tuned_pointer_head.safetensors','panel_selection.parquet','queue_keys.json'}}\n    archive.extractall(WORK)\n'''
    download = '''fetch = """
from huggingface_hub import snapshot_download
from pathlib import Path
import sys
work = Path(sys.argv[1])
snapshot_download('jaredpalmer/kev-0.8b',revision='bf75a6a8848ea6960ff2ed108d9ed44c2941174f',local_dir=work/'release',allow_patterns=['adapter_config.json','adapter_model.safetensors','head.pt'])
snapshot_download('Qwen/Qwen3.5-0.8B-Base',revision='dc7cdfe2ee4154fa7e30f5b51ca41bfa40174e68',local_dir=work/'base',allow_patterns=['config.json','model.safetensors.index.json','model.safetensors-00001-of-00001.safetensors','tokenizer.json','tokenizer_config.json'])
"""
subprocess.run([sys.executable, '-u', '-c', fetch, str(WORK)], check=True, timeout=2100)
env = dict(os.environ, PYTHONPATH=str(src), PYTHONDONTWRITEBYTECODE='1', HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1')
cmd = [sys.executable, '-u', str(WORK/'cloud_replay.py'), '--input-root', str(INPUT), '--workspace', str(WORK), '--output', str(OUT), '--max-seconds', '6900']
# To resume, attach a trusted prior notebook output and set KEV_PRIOR_OUTPUT to its kev_replay directory.
if os.environ.get('KEV_PRIOR_OUTPUT'):
    cmd += ['--resume', os.environ['KEV_PRIOR_OUTPUT']]
subprocess.run(cmd, check=True, env=env)
'''
    cells = [{"cell_type": "markdown", "metadata": {}, "source": [
        "# Private, frozen Kev LANL replay\n",
        "Prepared benchmark subset only; not the whole raw archive. Both frozen heads, same event features, no training.\n",
        "On Kaggle the account's private dataset is attached in kernel metadata. On Colab, a verified `portable-flow-inputs.bin` must already be attached under `/content`. Use only a private notebook with no paid capacity. On Tesla T4 use the explicitly gated precision variant.\n",
        "No dataset or credentials are embedded. This notebook contains the previously learned pointer head and predetermined roster only; keep it private.\n",
    ]}]
    for content in (setup, extract, download):
        compile(content, "<cloud notebook cell>", "exec")
        cells.append({"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [], "source": content.splitlines(keepends=True)})
    out = replay.HERE / ("private_kaggle_t4" if t4 else ("private_kaggle_thin" if thin else "private_kaggle"))
    out.mkdir(exist_ok=False)
    replay.dump_new(out / "kev_lanl_private.ipynb", {"nbformat": 4, "nbformat_minor": 4,
        "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"}, "language_info": {"name": "python"}, "accelerator": "GPU"}, "cells": cells})
    replay.dump_new(out / "kernel-metadata.json", {"id": KERNEL, "title": TITLE, "code_file": "kev_lanl_private.ipynb",
        "language": "python", "kernel_type": "notebook", "is_private": True, "enable_gpu": True, "enable_internet": True,
        "machine_shape": accelerator, "dataset_sources": [KAGGLE_SOURCE, f"{SUPPORT_SLUG}/{2 if t4 else 1}"] if thin else [KAGGLE_SOURCE], "competition_sources": [], "kernel_sources": [], "model_sources": []})
    if thin:
        u = replay.HERE / ("private_support_dataset_t4" if t4 else "private_support_dataset")
        u.mkdir(exist_ok=False)
        with (u / SUPPORT_FILE).open("xb") as f:
            f.write(packed)
        replay.dump_new(u / "dataset-metadata.json", {"id": SUPPORT_SLUG, "title": "Latmove Kev Frozen Bundle 20261124",
            "licenses": [{"name": "other"}], "description": "Private project support: frozen pointer-head checkpoint, runner and frozen evaluation row references. No underlying LANL events, raw features, credentials or predictions."})
    print(f"Private notebook from verified existing models and keys: {out}; bundle SHA256 {sha}")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--thin", action="store_true")
    p.add_argument("--accelerator", default="NvidiaL4")
    p.add_argument("--t4", action="store_true")
    cli = p.parse_args()
    main(cli.thin, cli.accelerator, cli.t4)

"""Package a bounded Colab Kev head-only pilot with pinned, verified inputs."""

import argparse
import base64
import gzip
import hashlib
import json
from pathlib import Path


def code(source: str) -> dict:
    return {
        "cell_type": "code", "metadata": {}, "source": source.splitlines(keepends=True),
        "execution_count": None, "outputs": [],
    }


def package(project: Path, output: Path) -> None:
    study = project / "results_tgn_jev_study"
    vendor = project / ".build/kev-0.8b-upstream"
    sources = {
        "kev/" + path.name: path.read_text(encoding="utf-8")
        for path in sorted((vendor / "kev").glob("*.py"))
    }
    if not {"kev/model.py", "kev/checkpoint.py", "kev/api.py"} <= sources.keys():
        raise ValueError("missing pinned Kev sources")
    sources["LICENSE"] = (vendor / "LICENSE").read_text(encoding="utf-8")
    runner = (study / "run_kev_pointer_pilot.py").read_text(encoding="utf-8")
    runner = runner.replace(
        'if not torch.cuda.is_available() or not torch.cuda.is_bf16_supported():',
        'if not torch.cuda.is_available():',
    ).replace(
        '    device = "cuda"\n',
        '    device = "cuda"\n'
        '    dtype = torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16\n',
    ).replace(
        'LoadOptions(dtype=torch.bfloat16,', 'LoadOptions(dtype=dtype,',
    ).replace(
        'bfloat16 base with merged, frozen release LoRA',
        'mixed-precision base with merged, frozen release LoRA',
    ).replace(
        '"gpu": torch.cuda.get_device_name(),',
        '"dtype": str(dtype), "gpu": torch.cuda.get_device_name(),',
    )
    sources["runner.py"] = runner
    inputs = {
        part: base64.b64encode((study / "kev_label_proxy" / part).read_bytes()).decode()
        for part in ("train.jsonl", "validation.jsonl", "receipt.json")
    }
    payload = json.dumps({"sources": sources, "inputs": inputs},
                         allow_nan=False, separators=(",", ":")).encode()
    digest = hashlib.sha256(payload).hexdigest()
    packed = base64.b64encode(gzip.compress(payload, mtime=0)).decode()
    bootstrap = f"""import base64, gzip, hashlib, json, os, subprocess, sys
from pathlib import Path
import torch
assert torch.cuda.is_available(), 'Select an available free GPU runtime for this notebook'
print(torch.cuda.get_device_name())
root = Path('/content/kev-head-pilot')
root.mkdir(exist_ok=True)
payload = gzip.decompress(base64.b64decode({packed!r}))
assert hashlib.sha256(payload).hexdigest() == {digest!r}
archive = json.loads(payload)
for name, text in archive['sources'].items():
    path = root / name
    assert path.resolve().is_relative_to(root.resolve())
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8')
(root / 'inputs').mkdir(exist_ok=True)
for name, data in archive['inputs'].items():
    assert Path(name).name == name
    (root / 'inputs' / name).write_bytes(base64.b64decode(data))
subprocess.run([sys.executable, '-m', 'pip', 'install', '--quiet',
    'transformers==5.17.0', 'peft==0.21.0', 'accelerate==1.15.0', 'safetensors'],
    check=True, timeout=480)
print('Verified pilot payload {digest}')
"""
    launch = """from huggingface_hub import hf_hub_download
from google.colab import files

repositories = [
    ('jaredpalmer/kev-0.8b', 'bf75a6a8848ea6960ff2ed108d9ed44c2941174f',
     root / 'adapter', ['adapter_config.json', 'adapter_model.safetensors', 'head.pt']),
    ('Qwen/Qwen3.5-0.8B-Base', 'dc7cdfe2ee4154fa7e30f5b51ca41bfa40174e68',
     root / 'base', ['config.json', 'model.safetensors-00001-of-00001.safetensors',
     'model.safetensors.index.json', 'tokenizer.json', 'tokenizer_config.json']),
]
for repository, revision, folder, names in repositories:
    for name in names:
        print('Downloading', repository, name, flush=True)
        hf_hub_download(repo_id=repository, revision=revision, filename=name, local_dir=folder)
output = root / 'result'
subprocess.run([sys.executable, str(root / 'runner.py'), str(root / 'inputs'),
    str(root / 'adapter'), str(root / 'base'), str(output), '--feature-batch', '8'],
    cwd=root, check=True, timeout=1800)
import shutil
archive = shutil.make_archive(str(root / 'kev-head-result'), 'zip', root_dir=output)
files.download(archive)
"""
    notebook = {
        "cells": [
            {"cell_type": "markdown", "metadata": {}, "source": [
                "# Kev-0.8B head-only comparison\n",
                "The fixed case-control task predicts published LANL annotation membership. "
                "No host identities, usernames, credentials, or raw records are included. "
                "The pinned released model is compared with a head-only update."
            ]},
            code(bootstrap),
            code(launch),
        ],
        "metadata": {
            "accelerator": "GPU",
            "colab": {"gpuType": "T4"},
            "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
        },
        "nbformat": 4, "nbformat_minor": 0,
    }
    with output.open("x", encoding="utf-8") as stream:
        json.dump(notebook, stream, indent=1)
    print(f"embedded payload SHA-256: {digest}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    package(args.project, args.output)

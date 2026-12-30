"""Stage separate private Kaggle and standalone Colab jobs for frozen Kev transfer."""

import ast
import base64
import hashlib
from io import BytesIO
import json
import zipfile

import run_replay as r


PREP = r.STUDY / "synthetic_auth_external/prepare_synthetic_auth.py"
BUNDLE = r.HERE / "private_support_dataset_t4/kev-frozen-weights-and-code.bin"
BUNDLE_SHA = "ce684ba4995150507ce860354e16588a6731ebe05bdb9f9200a194e502c447c9"


def code_cells():
    """Reuse the reviewed LANL setup for package installs, immutable source, and downloads."""
    notebook = json.loads((r.HERE / "private_kaggle_t4/kev_lanl_private.ipynb").read_text(encoding="utf-8"))
    setup, attachment, download = ["".join(x["source"]) for x in notebook["cells"] if x["cell_type"] == "code"]
    setup = setup.replace("'/tmp/kev-private-replay'", "'/tmp/kev-synth-auth-transfer'")
    setup = setup.replace("/kaggle/working/kev_replay", "/kaggle/working/kev_external_transfer").replace("/content/kev_replay_outputs", "/content/kev_external_transfer_outputs")
    setup = setup.replace("polars==1.43.2", "polars==1.35.2")
    setup = setup.replace("if not any(INPUT.rglob('portable-flow-inputs.bin')):\n    raise RuntimeError('Attach the private canonical portable-flow-inputs.bin to this runtime first.')\n", "")
    download = download.split("cmd = ", 1)[0]
    return setup, attachment, download


def build(colab):
    setup, attachment, download = code_cells()
    if colab:
        files = {"cloud_replay.py", "run_replay.py", "run_kev_pointer_pilot.py", "tuned_pointer_head.safetensors"}
        buffer = BytesIO()
        with zipfile.ZipFile(BUNDLE) as full, zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as minimal:
            for name in sorted(files):
                minimal.writestr(name, full.read(name))
        raw = buffer.getvalue()
        b64 = base64.b64encode(raw).decode("ascii")
        attachment = f'''payload = base64.b64decode({b64!r}, validate=True)
assert hashlib.sha256(payload).hexdigest() == {hashlib.sha256(raw).hexdigest()!r}
with zipfile.ZipFile(BytesIO(payload)) as archive:
    assert set(archive.namelist()) == {files!r}
    archive.extractall(WORK)
'''
    transfer = (r.HERE / "external_transfer.py").read_bytes()
    prepare = PREP.read_bytes()
    for src, name in ((transfer, "external_transfer.py"), (prepare, "prepare_synthetic_auth.py")):
        compile(src, name, "exec")
        attachment += f"(WORK/{name!r}).write_bytes({src!r})\n"
    run = f'''import json
PREP_SHA = {r.digest(PREP)!r}
assert hashlib.sha256((WORK/'prepare_synthetic_auth.py').read_bytes()).hexdigest() == PREP_SHA
FILENAME = 'synthetic_auth_events_180000.csv'
SOURCE = 'codewithdaniel1/synthetic-enterprise-auth-logs'
def candidate_manifest(p):
    try:
        m = json.loads(p.read_text())
        return m.get('source') == SOURCE + '/2' and m.get('preparer_sha256') == PREP_SHA
    except (OSError, ValueError):
        return False

candidates = [p.parent for p in INPUT.rglob('manifest.json') if p.parent.name == 'synthetic-auth' and candidate_manifest(p)]
if len(candidates) > 1:
    raise RuntimeError('Multiple verified prepared splits; attach just one')
if candidates:
    DATA = candidates[0]
else:
    candidates = list(INPUT.rglob(FILENAME))
    if not candidates and not KAGGLE:
        subprocess.run([sys.executable, '-m', 'pip', 'install', '--quiet', 'kagglehub'], check=True)
        fetch_public = "import kagglehub; print(kagglehub.dataset_download('codewithdaniel1/synthetic-enterprise-auth-logs/versions/2', path='synthetic_auth_events_180000.csv'))"
        downloaded = subprocess.check_output([sys.executable, '-c', fetch_public], text=True, timeout=300).splitlines()[-1]
        p = Path(downloaded)
        candidates = [p] if p.is_file() else list(p.rglob(FILENAME))
    if len(candidates) != 1:
        raise RuntimeError('One verified prepared synthetic-auth folder or one official v2 CSV must be available')
    DATA = WORK/'synthetic-auth'
    prepared = subprocess.run([sys.executable, str(WORK/'prepare_synthetic_auth.py'), '--source', str(candidates[0]), '--output', str(DATA)], env=env, capture_output=True, text=True)
    if prepared.returncode:
        raise RuntimeError('Source preparation failed: '+prepared.stderr[-3000:])
    print('Verified and prepared all 180,000 public synthetic events', flush=True)
argv = [sys.executable, '-u', str(WORK/'external_transfer.py'), '--dataset', str(DATA), '--workspace', str(WORK), '--output', str(OUT), '--max-seconds', '6900']
if os.environ.get('KEV_EXTERNAL_PRIOR_OUTPUT'):
    argv += ['--resume', os.environ['KEV_EXTERNAL_PRIOR_OUTPUT']]
subprocess.run(argv, env=env, check=True)
'''
    cells = [{"cell_type": "markdown", "metadata": {}, "source": [
        "# Private synthetic-auth frozen Kev transfer\n",
        "Keep this notebook private: the frozen tuned head is derived from the prior LANL research run. No credential is included or printed.\n",
        "Select an existing free GPU before running. This notebook uses pinned model weights and the publisher's version 2 CSV. On Colab it will use an uploaded CSV/normalized artifact if present, otherwise it requests the official public v2 file.\n",
        "Both heads use the exact original LANL question and only 11 causal observed-at-event features. Test is all 90,000 day 16–30 events. Synthetic labels do not mean real-world attack evidence. A partial run is not a performance result.\n",
    ]}]
    for text in (setup, attachment, download, run):
        module = ast.parse(text)
        compile(module, "<external notebook cell>", "exec")
        cells.append({"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [], "source": text.splitlines(keepends=True)})
    out = r.HERE / ("external_colab_minimal" if colab else "external_kaggle")
    out.mkdir(exist_ok=False)
    r.dump_new(out / "kev_synthetic_auth_private.ipynb", {"nbformat": 4,"nbformat_minor": 4,
        "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"}, "language_info": {"name": "python"}, "accelerator": "GPU"}, "cells": cells})
    if not colab:
        r.dump_new(out / "kernel-metadata.json", {"id": "supsen/latmove-kev-synthetic-auth-transfer-20261124", "title": "Latmove Kev Synthetic Auth Transfer 20261124",
            "code_file": "kev_synthetic_auth_private.ipynb", "language": "python", "kernel_type": "notebook", "is_private": True,
            "enable_gpu": True, "enable_internet": True, "machine_shape": "NvidiaTeslaT4",
            "dataset_sources": ["supsen/latmove-kev-frozen-bundle-20261124/2", "codewithdaniel1/synthetic-enterprise-auth-logs/2"],
            "competition_sources": [], "kernel_sources": ["supsen/latmove-synthetic-auth-prep-20261124/1"], "model_sources": []})
    print(out / "kev_synthetic_auth_private.ipynb", r.digest(out / "kev_synthetic_auth_private.ipynb"), flush=True)


if __name__ == "__main__":
    if r.digest(BUNDLE) != BUNDLE_SHA:
        raise ValueError("unexpected existing private support bundle")
    build(True)
    if not (r.HERE / "external_kaggle").exists():
        build(False)

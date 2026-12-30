"""Prepare a private Kaggle task from a preserved release; no runtime execution."""

import argparse
import base64
import hashlib
import json
import re
from pathlib import Path


FROZEN_MODELS = ("tgn_attn", "gru", "hybrid")
FROZEN_SELECTION_CHECK = [
    "if RESUME_POINTER:\n",
    "    frozen_pointer = json.loads(RESUME_POINTER.read_text())\n",
    "    frozen_name = frozen_pointer['file']\n",
    "    if (not isinstance(frozen_name, str) or frozen_name in ('', '.', '..') or Path(frozen_name).name != frozen_name or ':' in frozen_name or chr(92) in frozen_name):\n",
    "        raise ValueError('Frozen selection snapshot must be adjacent to its pointer')\n",
    "    frozen_archive = RESUME_POINTER.parent / frozen_name\n",
    "    with frozen_archive.open('rb') as handle:\n",
    "        if hashlib.file_digest(handle, 'sha256').hexdigest() != frozen_pointer['sha256']:\n",
    "            raise ValueError('Frozen selection snapshot SHA-256 mismatch')\n",
    "    frozen_prefix = ''\n",
    "else:\n",
    "    frozen_archive = INPUT\n",
    "    frozen_prefix = 'initial-state/'\n",
    "with zipfile.ZipFile(frozen_archive) as archive:\n",
    "    frozen_names = archive.namelist()\n",
    "    for model, pin in FROZEN_SELECTIONS.items():\n",
    "        member = frozen_prefix + f'evidence/results/lanl-flow/{model}-selection.json'\n",
    "        if frozen_names.count(member) != 1:\n",
    "            raise ValueError(f'Frozen selection missing or duplicate: {model}')\n",
    "        selection_bytes = archive.read(member)\n",
    "        if hashlib.sha256(selection_bytes).hexdigest() != pin['sha256']:\n",
    "            raise ValueError(f'Frozen selection SHA-256 mismatch: {model}')\n",
    "        selection = json.loads(selection_bytes)\n",
    "        if (not isinstance(selection, dict) or not isinstance(selection.get('chosen'), dict) or json.dumps(selection['chosen'], sort_keys=True, allow_nan=False) != json.dumps(pin['chosen'], sort_keys=True, allow_nan=False)):\n",
    "            raise ValueError(f'Frozen selection chosen configuration mismatch: {model}')\n",
]


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate frozen audit JSON key: {key}")
        result[key] = value
    return result


def _invalid_constant(value):
    raise ValueError(f"non-finite frozen audit JSON value: {value}")


def load_frozen_selections(path):
    """Read verified audit pins using only JSON; never import research code."""
    audit = json.loads(Path(path).read_text(encoding="utf-8"),
                       object_pairs_hook=_unique_object, parse_constant=_invalid_constant)
    if not isinstance(audit, list):
        raise ValueError("frozen selections must be a selection-audit.json list")
    pins = {}
    for record in audit:
        if not isinstance(record, dict) or set(record) != {"model", "sha256", "chosen"}:
            raise ValueError("frozen audit records require model, sha256 and chosen")
        model, checksum, chosen = record["model"], record["sha256"], record["chosen"]
        if not isinstance(model, str) or model not in FROZEN_MODELS:
            raise ValueError("frozen audit models must be exactly tgn_attn, gru and hybrid")
        if model in pins:
            raise ValueError(f"duplicate frozen audit model: {model}")
        if not isinstance(checksum, str) or not re.fullmatch(r"[0-9a-f]{64}", checksum):
            raise ValueError(f"invalid frozen audit SHA-256: {model}")
        if not isinstance(chosen, dict) or not chosen:
            raise ValueError(f"invalid frozen audit chosen configuration: {model}")
        json.dumps(chosen, allow_nan=False)
        pins[model] = {"sha256": checksum, "chosen": chosen}
    if set(pins) != set(FROZEN_MODELS):
        raise ValueError("frozen audit models must be exactly tgn_attn, gru and hybrid")
    return {model: pins[model] for model in FROZEN_MODELS}


def prepare(release, output, kernel_id, job, seeds, minutes, resume_kernel=None,
            probe_seconds=300, extra_kernels=(), branch_dataset=None, branch_package=None,
            frozen_selections=None):
    if output.exists():
        raise ValueError("notebook task destination must be new")
    if not re.fullmatch(r"[a-zA-Z0-9_-]+/[a-z0-9-]+", kernel_id):
        raise ValueError("kernel ID must be owner/slug")
    if resume_kernel and not re.fullmatch(r"[a-zA-Z0-9_-]+/[a-z0-9-]+(?:/\d+)?", resume_kernel):
        raise ValueError("resume kernel must be owner/slug[/version]")
    if any(not re.fullmatch(r"[a-zA-Z0-9_-]+/[a-z0-9-]+(?:/\d+)?", ref)
           for ref in extra_kernels):
        raise ValueError("extra kernels must be owner/slug[/version]")
    if branch_dataset and not re.fullmatch(r"[a-zA-Z0-9_-]+/[a-z0-9-]+(?:/\d+)?", branch_dataset):
        raise ValueError("branch Dataset must be owner/slug[/version]")
    branch_settings = None
    if branch_dataset:
        if not branch_package or job not in ("verify", "core", "controls", "report", "merge-report"):
            raise ValueError("branch Dataset requires a branch package and a snapshot-consuming job")
        branch_bytes = (branch_package / "branch-manifest.json").read_bytes()
        branch_manifest = json.loads(branch_bytes)
        expected_ref = f"{branch_manifest['dataset_id']}/{branch_manifest['dataset_version']}"
        if branch_dataset != expected_ref or branch_manifest["format"] != "portable-flow-branches-v1":
            raise ValueError("branch Dataset must pin the package's exact ID/version")
        branch_settings = [
            "branch_manifests = list(Path('/kaggle/input').rglob('branch-manifest.json'))\n",
            f"BRANCH_MANIFEST_SHA256 = {hashlib.sha256(branch_bytes).hexdigest()!r}\n",
            "branch_matches = [path for path in branch_manifests if hashlib.sha256(path.read_bytes()).hexdigest() == BRANCH_MANIFEST_SHA256]\n",
            "assert len(branch_matches) == 1, 'Attach the exact private branch Dataset version'\n",
            "branch_root = branch_matches[0].parent\n",
            "branches = json.loads(branch_matches[0].read_text())\n",
            f"assert branches['dataset_id'] + '/' + str(branches['dataset_version']) == {branch_dataset!r}\n",
            "branch_pointers = []\n",
            "for branch_name in ('core', 'static'):\n",
            "    record = branches[branch_name]\n",
            "    assert all(Path(record[key]).name == record[key] and ':' not in record[key] and chr(92) not in record[key] for key in ('pointer', 'snapshot'))\n",
            "    pointer_path = branch_root / record['pointer']\n",
            "    pointer = json.loads(pointer_path.read_text())\n",
            "    assert pointer['sha256'] == record['sha256'] and pointer['file'] == record['snapshot']\n",
            "    with (branch_root / record['snapshot']).open('rb') as handle:\n",
            "        assert hashlib.file_digest(handle, 'sha256').hexdigest() == record['sha256']\n",
            "    branch_pointers.append(pointer_path)\n",
            "assert json.loads(branch_pointers[0].read_text())['identity'] == json.loads(branch_pointers[1].read_text())['identity']\n",
            "RESUME_POINTER = branch_pointers[0]\n",
            "EXTRA_POINTERS = branch_pointers[1:]\n",
            "resume_request = {'branch_dataset': " + repr(branch_dataset) + ", 'manifest_sha256': BRANCH_MANIFEST_SHA256, 'pointer_path': str(RESUME_POINTER), 'pointer': json.loads(RESUME_POINTER.read_text()), 'additional_pointers': [json.loads(path.read_text()) for path in EXTRA_POINTERS]}\n",
            "Path('/kaggle/working/resume-request.json').write_text(json.dumps(resume_request, indent=2))\n",
            "print(resume_request)\n",
        ]
    selected = [int(seed) for seed in seeds.split(",")]
    if len(set(selected)) != len(selected) or any(seed not in range(42, 47) for seed in selected):
        raise ValueError("seeds must be unique members of 42..46")
    if job == "core" and any(seed != 42 for seed in selected) and frozen_selections is None:
        raise ValueError("core seeds 43..46 require --frozen-selections from the verified seed-42 audit")
    frozen_pins = load_frozen_selections(frozen_selections) if frozen_selections is not None else None
    if not 30 <= minutes <= 180:
        raise ValueError("minutes must be 30..180")
    if not 300 <= probe_seconds <= 1800:
        raise ValueError("probe duration must be 300..1800 seconds")
    notebook = json.loads((release / "kaggle/kaggle_flow_resume.ipynb").read_text(encoding="utf-8"))
    metadata = json.loads((release / "kaggle/kernel-metadata.json").read_text(encoding="utf-8"))
    if job == "viewer":
        if not resume_kernel:
            raise ValueError("viewer requires saved streaming output")
        notebook = json.loads((Path(__file__).resolve().parents[1] /
                               "notebooks/kaggle_stream_viewer.ipynb").read_text(encoding="utf-8"))
        metadata["dataset_sources"] = []
    if frozen_pins:
        settings = [index for index, cell in enumerate(notebook["cells"])
                    if cell.get("id") == "settings" and cell["cell_type"] == "code"]
        runs = [index for index, cell in enumerate(notebook["cells"])
                if cell.get("id") == "run" and cell["cell_type"] == "code"]
        if len(settings) != 1 or len(runs) != 1 or settings[0] >= runs[0]:
            raise ValueError("frozen selections require settings followed by a controller run cell")
        notebook["cells"][runs[0]]["source"] = [
            *FROZEN_SELECTION_CHECK, *notebook["cells"][runs[0]]["source"]]
    for cell in notebook["cells"]:
        if cell.get("id") != "settings":
            continue
        lines = []
        for line in cell["source"]:
            if line.startswith("JOB ="):
                line = f"JOB = {('verify' if job in ('stream', 'report', 'static', 'merge-report') else job)!r}\n"
            elif line.startswith("SEEDS ="):
                line = f"SEEDS = {seeds!r}\n"
            elif line.startswith("MINUTES ="):
                line = f"MINUTES = {minutes}\n"
            elif line.startswith("RESUME_POINTER =") and branch_settings:
                line = "".join(branch_settings)
            elif line.startswith("RESUME_POINTER =") and resume_kernel:
                if job == "merge-report":
                    selector_lines = [
                        "pointers = list(Path('/kaggle/input').rglob('latest.json'))\n",
                        "assert len(pointers) >= 2, 'Saved core/static outputs missing'\n",
                    ]
                    for index, source_ref in enumerate([resume_kernel, *extra_kernels]):
                        pattern = "-".join(source_ref.split("/")[1].split("-")[:5])
                        selector_lines.append(
                            f"matches_{index} = [path for path in pointers if {pattern!r} in str(path).lower()]\n"
                            f"assert len(matches_{index}) == 1, 'Expected one snapshot from {source_ref}'\n"
                            f"POINTER_{index} = matches_{index}[0]\n")
                    selector_lines += [
                        "RESUME_POINTER = POINTER_0\n",
                        "EXTRA_POINTERS = [POINTER_1]\n",
                    ]
                    line = "".join(selector_lines)
                else:
                    line = ("pointers = list(Path('/kaggle/input').rglob('latest.json'))\n"
                            "assert len(pointers) == 1, 'Attach exactly one saved snapshot output'\n"
                            "RESUME_POINTER = pointers[0]\n")
                line += (
                        "resume_request = {'pointer_path': str(RESUME_POINTER), "
                        "'pointer': json.loads(RESUME_POINTER.read_text())}\n"
                        "Path('/kaggle/working/resume-request.json').write_text("
                        "json.dumps(resume_request, indent=2))\n"
                        "print(resume_request)\n")
            lines.append(line)
        if frozen_pins:
            lines.append(f"FROZEN_SELECTIONS = {frozen_pins!r}\n")
        cell["source"] = lines
    if job == "stream":
        notebook["cells"].extend([
            {"cell_type": "markdown", "metadata": {}, "id": "stream-probe-notes", "source": [
                "## Generated-load notebook streaming probe\n",
                f"{probe_seconds} seconds at 10 events/second, using the saved trained engineering bundle. "
                "Measures internal HTTP/SSE delivery, duplicate handling and journal restart. "
                "Generated authentication events are not a held-out detection evaluation.\n",
            ]},
            {"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [],
             "id": "stream-probe", "source": [
                "assert result.returncode == 0, 'Portable verification must pass first'\n",
                "import os, signal\n",
                "PROBE = Path('/kaggle/working/stream-output')\n",
                "probe_env = dict(os.environ, PYTHONPATH=str(ROOT / 'controller/src') + ':' + "
                "str(ROOT / 'controller'), OMP_NUM_THREADS='1', MKL_NUM_THREADS='1', "
                "OPENBLAS_NUM_THREADS='1', CUDA_VISIBLE_DEVICES='')\n",
                "probe_command = [str(ROOT / 'venv/bin/python'), "
                "str(ROOT / 'controller/cloud/phase2/measure_stream.py'), "
                f"str(ROOT / 'inputs/serving'), str(PROBE), '--seconds', '{probe_seconds}', '--rate', '10']\n",
                "probe_process = subprocess.Popen(probe_command, env=probe_env, start_new_session=True)\n",
                "try:\n",
                f"    probe_code = probe_process.wait(timeout={probe_seconds + 300})\n",
                "finally:\n",
                "    try:\n",
                "        os.killpg(probe_process.pid, signal.SIGTERM)\n",
                "        time.sleep(2)\n",
                "        os.killpg(probe_process.pid, signal.SIGKILL)\n",
                "    except ProcessLookupError:\n",
                "        pass\n",
                "    probe_process.wait()\n",
                "assert probe_code == 0, 'Streaming probe failed; inspect service.log'\n",
                "receipt = json.loads((PROBE / 'receipt.json').read_text())\n",
                "print(json.dumps(receipt, indent=2))\n",
                "files = {}\n",
                "for path in sorted(PROBE.rglob('*')):\n",
                "    if path.is_file():\n",
                "        with path.open('rb') as handle:\n",
                "            files[path.relative_to(PROBE).as_posix()] = "
                "hashlib.file_digest(handle, 'sha256').hexdigest()\n",
                "(PROBE / 'artifact-manifest.json').write_text(json.dumps({"
                "'provider': 'kaggle', 'input_sha256': INPUT_SHA256, 'files': files, "
                f"'scope': 'generated load; {probe_seconds}-second notebook engineering measurement'}}, indent=2))\n",
                "assert receipt['status'] == 'passed', 'Probe targets missed; retain all measured results'\n",
             ]},
        ])
    if job == "report":
        if not resume_kernel and not branch_dataset:
            raise ValueError("report task requires a saved-output resume source")
        report_source = (Path(__file__).resolve().parents[1] /
                         "runtime/portable/report_flow.py").read_bytes()
        encoded = base64.b64encode(report_source).decode("ascii")
        checksum = hashlib.sha256(report_source).hexdigest()
        notebook["cells"].extend([
            {"cell_type": "markdown", "metadata": {}, "id": "flow-report-notes", "source": [
                "## Audit and report saved flow predictions\n",
                "A separately hashed reporting program reads the restored artifacts and archived "
                "research implementation. It regenerates validation-selected operating points and "
                "retains all missing runs. Five-seed uncertainty waits for all five matched pairs.\n",
            ]},
            {"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [],
             "id": "flow-report", "source": [
                "assert result.returncode == 0, 'Portable verification must pass first'\n",
                "import base64, os\n",
                f"report_source = base64.b64decode({encoded!r})\n",
                f"assert hashlib.sha256(report_source).hexdigest() == {checksum!r}\n",
                "report_program = BOOT / 'flow_report.py'\n",
                "report_program.write_bytes(report_source)\n",
                "report_env = dict(os.environ, OMP_NUM_THREADS='1', MKL_NUM_THREADS='1', "
                "OPENBLAS_NUM_THREADS='1', POLARS_MAX_THREADS='1', CUDA_VISIBLE_DEVICES='')\n",
                "report_env.pop('PYTHONPATH', None)\n",
                "subprocess.run([str(ROOT / 'venv/bin/python'), '-m', 'ruff', 'check', "
                "'--select', 'E9,F63,F7,F82', str(report_program)], check=True, timeout=60)\n",
                "report_command = [str(ROOT / 'venv/bin/python'), str(report_program), "
                "'--controller', str(ROOT / 'controller'), '--source', str(ROOT / 'training'), "
                "'--state', str(ROOT / 'state'), '--output', '/kaggle/working/flow-report']\n",
                "subprocess.run(report_command, env=report_env, check=True, timeout=600)\n",
             ]},
        ])
    if job == "static":
        program = (Path(__file__).resolve().parents[1] / "runtime/portable/run_static.py").read_bytes()
        encoded = base64.b64encode(program).decode("ascii")
        checksum = hashlib.sha256(program).hexdigest()
        notebook["cells"].extend([
            {"cell_type": "markdown", "metadata": {}, "id": "static-notes", "source": [
                "## Independent seed-42 static flow controls\n",
                "Archived rarity, Isolation Forest and supervised XGBoost consume the same flow "
                "splits. XGBoost retains its separate supervised group. This task owns a separate "
                "mutable snapshot; no neural expert cache is shared with another runtime.\n"]},
            {"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [],
             "id": "static-controls", "source": [
                "assert result.returncode == 0, 'Portable verification must pass first'\n",
                "import os, signal, base64\n",
                f"program = base64.b64decode({encoded!r})\n",
                f"assert hashlib.sha256(program).hexdigest() == {checksum!r}\n",
                "program_path = BOOT / 'run_static.py'\n",
                "program_path.write_bytes(program)\n",
                "child_env = dict(os.environ, OMP_NUM_THREADS='1', MKL_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1', POLARS_MAX_THREADS='1', CUDA_VISIBLE_DEVICES='')\n",
                "child_env.pop('PYTHONPATH', None)\n",
                "subprocess.run([str(ROOT / 'venv/bin/python'), '-m', 'ruff', 'check', '--select', 'E9,F63,F7,F82', str(program_path)], check=True, timeout=60)\n",
                "command = [str(ROOT / 'venv/bin/python'), str(program_path), '--controller', str(ROOT / 'controller'), '--source', str(ROOT / 'training'), '--dataset', str(ROOT / 'inputs/dataset'), '--state', str(ROOT / 'state'), '--seconds', '900']\n",
                "started = time.time()\n",
                "process = subprocess.Popen(command, env=child_env, start_new_session=True)\n",
                "code = 1\n",
                "try:\n",
                "    code = process.wait(timeout=900)\n",
                "except subprocess.TimeoutExpired:\n",
                "    code = 124\n",
                "finally:\n",
                "    try:\n",
                "        os.killpg(process.pid, signal.SIGTERM)\n",
                "        time.sleep(2)\n",
                "        os.killpg(process.pid, signal.SIGKILL)\n",
                "    except ProcessLookupError:\n",
                "        pass\n",
                "    process.wait()\n",
                "    snapshot_code = 'import json; from pathlib import Path; from runtime.portable.artifacts import snapshot,prune_snapshots; store=Path(' + repr(str(STORE)) + '); identity=json.loads((store/\"latest.json\").read_text())[\"identity\"]; pointer=snapshot(Path(' + repr(str(ROOT / 'state')) + '),store,identity); prune_snapshots(store,identity); print(json.dumps(pointer))'\n",
                "    export_env = dict(child_env, PYTHONPATH=str(ROOT / 'controller'))\n",
                "    subprocess.run([str(ROOT / 'venv/bin/python'), '-c', snapshot_code], env=export_env, check=True, timeout=300)\n",
                "    (STORE / 'static-status.json').write_text(json.dumps({'job': 'static-controls', 'returncode': code, 'state': 'complete' if code == 0 else 'interrupted' if code == 124 else 'failed', 'started_unix': started, 'finished_unix': time.time(), 'program_sha256': hashlib.sha256(program).hexdigest(), 'scope': 'three requested seed-42 static controls'}, indent=2))\n",
                "assert code == 0, 'Static controls failed/interrupted; inspect preserved output'\n",
            ]},
        ])
    if job == "merge-report":
        if not branch_dataset and (not resume_kernel or not extra_kernels):
            raise ValueError("merge-report requires core/static snapshot refs")
        merge_source = (Path(__file__).resolve().parents[1] /
                        "runtime/portable/merge_flow.py").read_bytes()
        report_source = (Path(__file__).resolve().parents[1] /
                         "runtime/portable/report_flow.py").read_bytes()
        merge_tests = (Path(__file__).resolve().parents[1] /
                       "tests/phase2/test_flow_branches.py").read_bytes()
        encoded_merge = base64.b64encode(merge_source).decode("ascii")
        encoded_report = base64.b64encode(report_source).decode("ascii")
        encoded_tests = base64.b64encode(merge_tests).decode("ascii")
        merge_hash = hashlib.sha256(merge_source).hexdigest()
        report_hash = hashlib.sha256(report_source).hexdigest()
        notebook["cells"].extend([
            {"cell_type": "markdown", "metadata": {}, "id": "merge-report-notes", "source": [
                "## Merge verified prediction branches and audit results\n",
                "Restore one core and one or more independent static-output snapshots with identical "
                "input, protocol, source and dependency identities. Merge only non-conflicting "
                "hash-verified bytes. Recompute the registered full artifact audit online, then "
                "report available runs, actual operating points and pending runs.\n"]},
            {"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [],
             "id": "merge-report", "source": [
                "assert result.returncode == 0, 'Portable verification must pass first'\n",
                "import os, base64, shutil\n",
                f"merge_bytes = base64.b64decode({encoded_merge!r})\n",
                f"report_bytes = base64.b64decode({encoded_report!r})\n",
                f"test_bytes = base64.b64decode({encoded_tests!r})\n",
                f"assert hashlib.sha256(merge_bytes).hexdigest() == {merge_hash!r}\n",
                f"assert hashlib.sha256(report_bytes).hexdigest() == {report_hash!r}\n",
                f"assert hashlib.sha256(test_bytes).hexdigest() == {hashlib.sha256(merge_tests).hexdigest()!r}\n",
                "merge_program = BOOT / 'merge_flow.py'\n",
                "report_program = BOOT / 'flow_report.py'\n",
                "merge_program.write_bytes(merge_bytes)\n",
                "report_program.write_bytes(report_bytes)\n",
                "test_program = BOOT / 'test_flow_branches.py'\n",
                "test_program.write_bytes(test_bytes)\n",
                "child_env = dict(os.environ, OMP_NUM_THREADS='1', MKL_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1', POLARS_MAX_THREADS='1', CUDA_VISIBLE_DEVICES='')\n",
                "child_env.pop('PYTHONPATH', None)\n",
                "for program in (merge_program, report_program, test_program):\n",
                "    subprocess.run([str(ROOT / 'venv/bin/python'), '-m', 'ruff', 'check', '--select', 'E9,F63,F7,F82', str(program)], env=child_env, check=True, timeout=60)\n",
                "with (STORE / 'branch-tests.log').open('w') as test_log:\n",
                "    subprocess.run([str(ROOT / 'venv/bin/python'), '-m', 'pytest', str(test_program), '-q', '--junitxml', str(STORE / 'branch-tests.xml')], env=dict(child_env, PYTHONPATH=str(ROOT / 'controller')), stdout=test_log, stderr=subprocess.STDOUT, check=True, timeout=120)\n",
                "MERGED = Path('/tmp/latmove-merged-state')\n",
                "merge_args = [str(ROOT / 'venv/bin/python'), str(merge_program), '--primary', str(STORE / 'latest.json'), '--state', str(MERGED), '--store', str(STORE), '--input-sha256', INPUT_SHA256]\n",
                "for pointer in EXTRA_POINTERS:\n",
                "    merge_args += ['--additional', str(pointer)]\n",
                "subprocess.run(merge_args, env=dict(child_env, PYTHONPATH=str(ROOT / 'controller')), check=True, timeout=600)\n",
                "report_command = [str(ROOT / 'venv/bin/python'), str(report_program), '--controller', str(ROOT / 'controller'), '--source', str(ROOT / 'training'), '--state', str(MERGED), '--output', '/kaggle/working/flow-report']\n",
                "report_env = dict(child_env, PYTHONPATH=str(ROOT / 'controller'))\n",
                "subprocess.run(report_command, env=report_env, check=True, timeout=600)\n",
                "shutil.copytree('/kaggle/working/flow-report', MERGED / 'evidence/reports/flow-20261115')\n",
                "finalize_code = 'import json; from pathlib import Path; from runtime.portable.artifacts import snapshot,prune_snapshots,write_json; store=Path(' + repr(str(STORE)) + '); identity=json.loads((store/\"latest.json\").read_text())[\"identity\"]; pointer=snapshot(Path(' + repr(str(MERGED)) + '),store,identity); prune_snapshots(store,identity); write_json(store/\"session-status.json\",{\"state\":\"complete\",\"job\":\"merge-report\",\"provider\":\"kaggle\",\"snapshot\":pointer,\"verified_runs\":len(json.loads(Path(\"/kaggle/working/flow-report/result-audit.json\").read_text())[\"verified_runs\"])})'\n",
                "subprocess.run([str(ROOT / 'venv/bin/python'), '-c', finalize_code], env=dict(child_env, PYTHONPATH=str(ROOT / 'controller')), check=True, timeout=300)\n",
                "print((Path('/kaggle/working/flow-report/summary.md')).read_text())\n",
             ]},
        ])
    metadata.update(id=kernel_id, title=kernel_id.split("/")[1].replace("-", " ").title(),
                    kernel_sources=[resume_kernel, *extra_kernels] if resume_kernel and not branch_dataset else [],
                    is_private=True, enable_gpu=False, enable_internet=job != "viewer")
    if branch_dataset:
        metadata["dataset_sources"] = [*metadata["dataset_sources"], branch_dataset]
    output.mkdir(parents=True)
    for name, value in (("kaggle_flow_resume.ipynb", notebook), ("kernel-metadata.json", metadata)):
        (output / name).write_text(json.dumps(value, indent=2), encoding="utf-8")
    print(json.dumps({"task": str(output), "kernel": kernel_id, "job": job,
                      "seeds": selected, "minutes": minutes, "resume_kernel": resume_kernel,
                      "branch_dataset": branch_dataset}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--kernel-id", required=True)
    parser.add_argument("--resume-kernel")
    parser.add_argument("--extra-kernel", action="append", default=[])
    parser.add_argument("--branch-dataset")
    parser.add_argument("--branch-package", type=Path)
    parser.add_argument("--frozen-selections", type=Path,
                        help="verified selection-audit.json for tgn_attn, gru and hybrid; required for core seeds 43..46")
    parser.add_argument("--job", choices=["verify", "core", "controls", "static", "stream", "report", "merge-report", "viewer"], default="verify")
    parser.add_argument("--seeds", default="42")
    parser.add_argument("--minutes", type=int, default=90)
    parser.add_argument("--probe-seconds", type=int, default=300)
    args = parser.parse_args()
    prepare(args.release, args.output, args.kernel_id, args.job, args.seeds, args.minutes,
            args.resume_kernel, args.probe_seconds, args.extra_kernel,
            args.branch_dataset, args.branch_package, args.frozen_selections)

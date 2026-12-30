"""Package a relocatable Windows x64 analyst app. Never copy the research checkout or venv."""

import argparse
import base64
import csv
import hashlib
import json
import os
import sys
from importlib.metadata import distributions
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
MODELS = ("data/splits", "features/causal_features", "features/counterfactual_auth",
          "features/message_encoder", "models/base", "models/tgn", "training/checkpoint",
          "training/negative_sampling", "streaming/state", "streaming/bundle", "streaming/engine",
          "api/live_schemas", "contracts", "config")
UI_FILES = ("app.mjs", "console.css", "icons.mjs", "index.html", "mark.svg", "model.mjs",
            "topology.mjs", "views.mjs", "log-import.mjs", "investigation.mjs")
SHADOW_DISTS = (
    ("polars-1.43.2.dist-info", "polars", "084fcbcf8bc710be50b37d7466742113a2777cecde627f1d428149e0b1ab669e"),
    ("polars_runtime_32-1.43.2.dist-info", "_polars_runtime_32", "7fc45f6423a87ac4545d3e3dcade376760f32d942feb19b8bc8df4fbad2494a3"))


def application_files(root: Path):
    paths = [f"scripts/{s}.py" for s in ("tracepoint", "ops_store", "ops_ingest",
                                          "tracepoint_import", "tracepoint_pilot", "windows_export",
                                          "continuity_replay", "continuity_model", "continuity_features",
                                          "observed_auth_replay", "observed_auth_capture", "observed_path_fit")]
    paths += ["demo/ops-data/seed.json", "demo/ops-data/recorded-example.jsonl",
              "delivery/continuity-edition/Tracepoint-Study.html", "delivery/observed-edition/Tracepoint-Paths.html",
              "scripts/tracepoint_shadow_score.py", "artifacts/shadow/demo.jsonl"]
    paths += ["src/latmove_tgn/phase3/candidates.py",
              "artifacts/continuity-edition/replay-trees.json", "artifacts/continuity-edition/example.jsonl"]
    paths += ["artifacts/observed-edition/path-model.json", "artifacts/observed-edition/development-receipt.json"]
    for name in ("receipt.json", "tgnn-42.npz", "tgnn-43.npz", "tgnn-44.npz"):
        yield ("artifacts/continuity-edition/event-model/" + name,
               root / "results_final_delivery/multisite_fit_v1/multi_source" / name)
    paths += [f"demo/ops-console/{s}" for s in UI_FILES]
    paths += [f"artifacts/windows-trained-prototype/bundle/{s}" for s in
              ("model.pt", "bundle.json", "export-receipt.json")]
    modules = {*MODELS, "__init__"}
    modules.update(x.split("/")[0] + "/__init__" for x in MODELS if "/" in x)
    paths += [f"src/latmove_tgn/{s}.py" for s in sorted(modules)]
    for name in sorted(paths):
        yield name, root / name
    for name in ("OPEN-TRACEPOINT.cmd", "OPEN-PILOT.cmd", "OPEN-SHADOW.cmd",
                 "READ-ME-FIRST.txt", "PILOT-README.txt"):
        yield name, root / "packaging" / "tracepoint" / name
    yield "SCORE-LOG.cmd", root / "packaging/continuity-edition/SCORE-LOG.cmd"
    yield "SCORE-PATHS.cmd", root / "packaging/observed-edition/SCORE-PATHS.cmd"
    yield "shadow_runtime/network.py", root / "results_final_delivery/supervised_temporal_shadow/network.py"
    for name in ("model.json", "weights.npz"):
        yield "artifacts/shadow/model/" + name, root / "results_final_delivery/supervised_temporal_shadow_v1/model" / name


def shadow_wheel_files(source: Path):
    """Exactly the installed members of the two pinned local Polars wheels, never a venv tree."""
    source = source.resolve(strict=True)
    for meta, module, record_sha in SHADOW_DISTS:
        record = source / meta / "RECORD"
        if not record.is_file() or hashlib.sha256(record.read_bytes()).hexdigest() != record_sha:
            raise ValueError("Missing or changed pinned wheel RECORD: " + meta)
        with record.open(encoding="utf-8", newline="") as rows:
            for name, encoded, _ in csv.reader(rows):
                rel = Path(name)
                if (rel.is_absolute() or ".." in rel.parts or rel.parts[0] not in (meta,module)
                    or name.endswith((".pyc",".pth")) or "__pycache__" in rel.parts):
                    raise ValueError("Disallowed wheel member: " + name)
                path = (source / rel).resolve(strict=True)
                if not path.is_relative_to(source):
                    raise ValueError("Wheel member escaped source")
                if path != record:
                    with path.open("rb") as file:
                        digest = hashlib.file_digest(file, "sha256").digest()
                    expected = "sha256=" + base64.urlsafe_b64encode(digest).decode().rstrip("=")
                    if encoded != expected:
                        raise ValueError("Wheel member hash mismatch: " + name)
                yield "engine/Lib/site-packages/" + rel.as_posix(), path


def runtime_files(base: Path, deps: Path):
    for name in ("python.exe", "python3.dll", "python311.dll", "vcruntime140.dll",
                 "vcruntime140_1.dll", "LICENSE.txt"):
        yield "engine/" + name, base / name
    for folder in ("DLLs", "Lib"):
        root = base / folder
        for file in sorted(root.rglob("*")):
            relative = file.relative_to(root)
            if (file.is_file() and relative.parts[0] not in {"site-packages", "test", "idlelib",
                    "tkinter", "ensurepip", "venv", "turtledemo"} and "__pycache__" not in
                    relative.parts and file.suffix not in {".pyc", ".pyo"}):
                yield "engine/" + folder + "/" + relative.as_posix(), file
    for file in sorted(deps.rglob("*")):
        rel = file.relative_to(deps)
        if (not file.is_file() or rel.parts[0] in {"bin", "Scripts", ".lock"} or
                "__pycache__" in rel.parts or file.suffix in {".pyc", ".pyo", ".pth"} or
                rel.parts[:2] == ("torch", "include") or file.name in
                {"direct_url.json", "uv_cache.json"}):
            continue
        yield "engine/Lib/site-packages/" + rel.as_posix(), file


def build(deps: Path, output: Path, shadow_deps: Path | None = None, extra_files=()):
    if sys.platform != "win32" or sys.version_info[:2] != (3, 11):
        raise RuntimeError("Build with the project's Windows x64 CPython 3.11 environment")
    versions = {d.metadata["Name"]: d.version for d in distributions(path=[str(deps.resolve())])}
    if not versions.get("torch", "").endswith("+cpu"):
        raise ValueError("Use an isolated CPU-only PyTorch wheel target")
    if deps.resolve() == (Path(sys.prefix)/"Lib/site-packages").resolve() or (deps / "pip").exists():
        raise ValueError("Refusing an environment tree as the CPU target")
    shadow_deps = shadow_deps or (Path(sys.prefix)/"Lib/site-packages")
    versions.update({"polars":"1.43.2","polars-runtime-32":"1.43.2"})
    output.parent.mkdir(parents=True, exist_ok=True)
    staging = output.with_suffix(".part")
    entries: dict[str, str] = {}
    with ZipFile(staging, "w", compression=ZIP_DEFLATED, compresslevel=3) as archive:
        def put(name: str, data: bytes):
            if name in entries:
                raise ValueError("Duplicate packaged path: " + name)
            info = ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, data, compresslevel=3)
            entries[name] = hashlib.sha256(data).hexdigest()

        for name, path in application_files(ROOT):
            put(name, path.read_bytes())
        for name, path in extra_files:
            put(name, path.read_bytes())
        for name, path in runtime_files(Path(sys.base_prefix), deps):
            put(name, path.read_bytes())
        for name, path in shadow_wheel_files(shadow_deps):
            put(name, path.read_bytes())
        # An isolated CPython path file disables registry, PYTHONPATH and user-site imports.
        put("engine/python311._pth", b"Lib\r\nDLLs\r\nLib/site-packages\r\n..\r\n../src\r\n")
        manifest = {"format": 1, "platform": "windows-x86_64", "python": sys.version.split()[0],
                    "packages": versions, "sha256": entries}
        put("RELEASE-MANIFEST.json", json.dumps(manifest, indent=2, sort_keys=True).encode())
    os.replace(staging, output)
    print(f"{output}: {output.stat().st_size:,} bytes, {len(entries):,} files.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deps", type=Path, required=True, help="Isolated uv --target CPU wheels")
    parser.add_argument("--out", type=Path, default=ROOT / "delivery/Tracepoint-Windows-x64.zip")
    parser.add_argument("--shadow-deps", type=Path, help="Read only the two pinned Polars wheel inventories here")
    args = parser.parse_args()
    build(args.deps, args.out, args.shadow_deps)

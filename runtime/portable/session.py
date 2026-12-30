"""Bounded Kaggle/Colab session; all ML execution is in hosted subprocesses."""

import argparse
import json
import os
import platform
import signal
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from runtime.portable.artifacts import (  # noqa: E402
    digest,
    extract_checked,
    prune_snapshots,
    restore,
    snapshot,
    verify_files,
    write_json,
)

TRAINING_SHA256 = "a9919dfea76cb37b78aff789e18b7f2aeaa351d4a8d7576c9f7d6d939f30d489"


def interrupted(signum, frame):
    raise KeyboardInterrupt(f"session signal {signum}")


def provider():
    if platform.system() != "Linux":
        raise RuntimeError("This entry point only executes in hosted Kaggle or Colab")
    if Path("/kaggle/input").is_dir() and "KAGGLE_KERNEL_RUN_TYPE" in os.environ:
        return "kaggle"
    if Path("/content").is_dir() and any(
            name in os.environ for name in ("COLAB_RELEASE_TAG", "COLAB_BACKEND_VERSION")):
        return "colab"
    raise RuntimeError("Hosted Kaggle/Colab markers not detected; local/AWS execution rejected")


def command(args, log, cwd, env, timeout):
    print("Running:", " ".join(map(str, args)), flush=True)
    started = time.monotonic()
    with Path(log).open("w", encoding="utf-8") as handle:
        process = subprocess.Popen(list(map(str, args)), cwd=cwd, env=env,
                                   stdout=handle, stderr=subprocess.STDOUT)
        try:
            while process.poll() is None:
                if time.monotonic() - started >= timeout:
                    process.terminate()
                    try:
                        process.wait(timeout=30)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()
                    return 124
                time.sleep(2)
            return process.returncode
        except BaseException:
            process.terminate()
            try:
                process.wait(timeout=30)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
            raise


def execute(args):
    actual_provider = provider()
    signal.signal(signal.SIGTERM, interrupted)
    if not 30 <= args.minutes <= 180:
        raise ValueError("session minutes must be 30..180, including a 15-minute export buffer")
    if args.root.exists():
        raise ValueError("session root must be new; resume from a snapshot into a fresh session")
    seeds = [int(seed) for seed in args.seeds.split(",")]
    if not seeds or len(set(seeds)) != len(seeds) or any(s not in range(42, 47) for s in seeds):
        raise ValueError("seeds must be unique members of 42..46")
    if args.root.resolve() == args.store.resolve() or args.store.resolve().is_relative_to(
            args.root.resolve()):
        raise ValueError("snapshot store must be outside the ephemeral session root")
    args.root.mkdir(parents=True)
    evidence = args.root / "evidence"
    evidence.mkdir()
    started = time.time()
    deadline = started + (args.minutes - 15) * 60
    write_json(evidence / "session-status.json", {"state": "preparing", "provider": actual_provider,
        "started_unix": started, "job": args.job, "input_sha256": args.input_sha256,
        "gpu_requested": False, "minutes": args.minutes})
    archive_root = args.root / "inputs"
    controller = args.root / "controller"
    state = args.root / "state"
    identity = None
    stop = threading.Event()
    thread = None
    code = 1
    error = None
    final_snapshot = None
    try:
        write_json(evidence / "host.json", {
            "provider": actual_provider, "python": platform.python_version(),
            "platform": platform.platform(), "cpu_count": os.cpu_count(),
            "ram_bytes": os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES"),
            "free_disk_bytes": shutil.disk_usage(args.root).free,
            "thread_limit": 1, "device": "cpu", "work_deadline_unix": deadline,
            "outer_minutes": args.minutes, "export_reserve_seconds": 900,
        })
        if shutil.disk_usage(args.root).free < 10 * 1024**3:
            raise RuntimeError("At least 10 GiB free runtime disk is required for setup/restore")
        extract_checked(args.input, archive_root, args.input_sha256)
        manifest = json.loads((archive_root / "manifest.json").read_text())
        if (manifest["format"] != "portable-flow-input-v1"
                or manifest["training_source_sha256"] != TRAINING_SHA256):
            raise ValueError("unsupported or unexpected portable input identity")
        verify_files(archive_root, manifest)
        extract_checked(archive_root / "controller.zip", controller,
                        manifest["files"]["controller.zip"]["sha256"])
        training = args.root / "training"
        extract_checked(archive_root / "training-source.zip", training, TRAINING_SHA256)
        identity = {"input_sha256": args.input_sha256, "training_source_sha256": TRAINING_SHA256,
                    "dataset_hash": manifest["dataset_hash"], "device": "cpu",
                    "requirements_sha256": digest(controller / "runtime/portable/requirements.txt"),
                    "constraints_sha256": digest(controller / "runtime/portable/constraints.txt"),
                    "research_protocol_sha256": manifest["research_protocol_sha256"],
                    "runtime_amendment_sha256": manifest["runtime_amendment_sha256"],
                    "python": "3.12.3"}
        if args.resume:
            restore(args.resume, state, identity)
        else:
            shutil.copytree(archive_root / "initial-state", state)
        store = args.store
        store.mkdir(parents=True, exist_ok=True)
        write_json(evidence / "storage-policy.json", {
            "store": str(store), "provider": actual_provider,
            "durability": "Drive-mounted archive" if actual_provider == "colab" else
                          "Kaggle working outputs: durable only after saved version/export",
            "free_disk_gib": shutil.disk_usage(args.root).free / 1024**3,
            "retain_generations": 2, "periodic_export_seconds": 300})

        def publish():
            pointer = snapshot(state, store, identity)
            prune_snapshots(store, identity)
            write_json(evidence / "last-snapshot.json", pointer)
            print("Committed snapshot:", pointer["file"], flush=True)
            return pointer

        def checkpoint_loop():
            while not stop.wait(300):
                try:
                    publish()
                except Exception as exception:
                    write_json(evidence / "snapshot-error.json", {"error": repr(exception)})

        initial = publish()
        probe = args.root / "restore-probe"
        restore(store / (initial["file"] + ".json"), probe, identity)
        write_json(evidence / "restore-check.json", {
            "state": "passed", "snapshot_sha256": initial["sha256"],
            "scope": "same-session archive readback; fresh-provider-session restore still required"})
        shutil.rmtree(probe)
        thread = threading.Thread(target=checkpoint_loop, daemon=True)
        thread.start()
        env = dict(os.environ, OMP_NUM_THREADS="1", MKL_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1",
                   POLARS_MAX_THREADS="1", NUMEXPR_NUM_THREADS="1", PYTHONUNBUFFERED="1",
                   CUDA_VISIBLE_DEVICES="", PIP_DISABLE_PIP_VERSION_CHECK="1",
                   PYTHONPATH=f"{controller / 'src'}:{controller}",
                   STAR_TGN_DEADLINE=str(deadline))
        # Isolate the historical CPU runtime rather than modifying notebook packages.
        environment = args.root / "venv"
        python = environment / "bin/python"

        def checked(argv, filename, seconds=600, cwd=controller, child_env=env):
            remaining = int(deadline - time.time())
            if remaining <= 0:
                raise TimeoutError("session work deadline reached")
            result = command(argv, evidence / filename, cwd, child_env, min(seconds, remaining))
            if result in (75, 124):
                raise TimeoutError(f"{filename}: bounded command stopped with exit {result}")
            if result:
                raise RuntimeError(f"{filename}: command failed with exit {result}; inspect log")

        bootstrap = args.root / "bootstrap-tools"
        checked([sys.executable, "-m", "pip", "install", "--no-cache-dir", "--target", bootstrap,
                 "uv==0.9.5"], "uv-install.log")
        bootstrap_env = dict(env, PYTHONPATH=str(bootstrap),
                             UV_PYTHON_INSTALL_DIR=str(args.root / "python"),
                             UV_CACHE_DIR=str(args.root / "uv-cache"))
        checked([sys.executable, "-m", "uv", "venv", "--python", "3.12.3", "--seed", environment],
                "venv.log", child_env=bootstrap_env)
        constraints = controller / "runtime/portable/constraints.txt"
        checked([python, "-m", "pip", "install", "torch==2.15.0+cpu",
                 "--no-cache-dir", "-c", constraints,
                 "--index-url", "https://download.pytorch.org/whl/cpu"],
                "torch-install.log", 900)
        checked([python, "-m", "pip", "install", "--no-cache-dir", "-c", constraints, "-r",
                 controller / "runtime/portable/requirements.txt"], "dependencies-install.log", 900)
        checked([python, "-m", "pip", "check"], "pip-check.log")
        checked([python, "-m", "pip", "freeze"], "dependencies.txt")
        checked([python, "-c", "import json,platform,torch; "
                 "print(json.dumps({'python':platform.python_version(),"
                 "'torch':torch.__version__,'platform':platform.platform()}))"], "environment.json")
        checked([python, "-m", "ruff", "check", "--select", "E9,F63,F7,F82",
                 "runtime/portable", "tests/phase2/test_portable.py",
                 "cloud/phase2/flow_continue.py", "cloud/phase2/flow_sync.py",
                 "tests/phase2/test_flow_resume.py"], "ruff.log")
        checked([python, "-m", "pytest", "tests/phase2", "-q", "--junitxml",
                  evidence / "pytest.xml"], "verification.log", 600)
        source_env = env.copy()
        source_env.pop("PYTHONPATH", None)
        # Run optimizer and same-expert arithmetic tests against the actual archived
        # trainer in a clean interpreter, not just against the current checkout.
        checked([python, controller / "runtime/portable/verify_archived.py",
                 "--source", training, "--report", evidence / "archived-pytest.xml"],
                "archived-verification.log", 600,
                training, source_env)
        flow = [python, controller / "cloud/phase2/flow_continue.py",
                "--source", training, "--dataset", archive_root / "dataset",
                "--cache", state / "cache", "--evidence", state / "evidence",
                "--seeds", args.seeds, "--stages", "core" if args.job != "controls" else "controls"]
        checked([*flow, "--audit-only"], "cache-audit.log", 1500, training, source_env)
        checked([python, "-c", "from pathlib import Path; "
                  "from latmove_tgn.streaming.bundle import InferenceBundle; "
                  f"b=InferenceBundle(Path({str(archive_root / 'serving')!r})); print(b.bundle_hash)"],
                 "serving-bundle.txt")
        if args.job == "verify":
            code = 0
        else:
            remaining = max(1, int(deadline - time.time()) + 60)
            code = command(flow, state / "evidence/flow-driver.log",
                           training, source_env, remaining)
    except (TimeoutError, KeyboardInterrupt) as exception:
        code, error = 75, repr(exception)
        print(error, flush=True)
    except Exception as exception:
        error = repr(exception)
        print(error, flush=True)
    finally:
        stop.set()
        if thread:
            thread.join()
        status = {"state": "complete" if code == 0 else
                  "interrupted" if code in (75, 124) else "failed", "returncode": code,
                  "job": args.job, "provider": actual_provider, "started_unix": started,
                   "finished_unix": time.time(), "error": error,
                   "input_sha256": args.input_sha256, "gpu_requested": False,
                   "scope": "verification only" if args.job == "verify" else "requested stages/seeds",
                   "seeds": seeds, "minutes": args.minutes}
        write_json(evidence / "session-status.json", status)
        if state.exists() and identity:
            shutil.copytree(evidence, state / "evidence/session-receipts" / str(int(started)))
            try:
                final_snapshot = publish()
            except Exception as exception:
                code = 1
                status.update(state="failed", snapshot_error=repr(exception), returncode=1)
                write_json(evidence / "session-status.json", status)
        if final_snapshot:
            write_json(evidence / "last-snapshot.json", final_snapshot)
        args.store.mkdir(parents=True, exist_ok=True)
        shutil.copytree(evidence, args.store / "receipts" / str(int(started)))
        write_json(args.store / "session-status.json", status)
        print(json.dumps(status, indent=2), flush=True)
    return code


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--input-sha256", required=True)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--store", type=Path, required=True)
    parser.add_argument("--resume", type=Path)
    parser.add_argument("--job", choices=["verify", "core", "controls"], default="verify")
    parser.add_argument("--seeds", default="42")
    parser.add_argument("--minutes", type=int, default=90)
    raise SystemExit(execute(parser.parse_args()))

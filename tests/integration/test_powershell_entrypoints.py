import json
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

from latmove_tgn.reporting.validate import validate_results

PROJECT_ROOT = Path(__file__).resolve().parents[2]
ENTRYPOINTS = (
    "run_project.ps1",
    "start_app.ps1",
    "stop_app.ps1",
    "verify_project.ps1",
)


def _powershell(*arguments: str, timeout: int = 180) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", *arguments],
        cwd=PROJECT_ROOT,
        text=True,
        capture_output=True,
        timeout=timeout,
        check=False,
    )


def test_entrypoints_parse_without_powershell_errors() -> None:
    for name in ENTRYPOINTS:
        path = PROJECT_ROOT / name
        assert path.is_file(), f"missing entry point: {name}"
        escaped = str(path).replace("'", "''")
        command = (
            "$tokens=$null;$errors=$null;"
            f"[System.Management.Automation.Language.Parser]::ParseFile('{escaped}',"
            "[ref]$tokens,[ref]$errors)|Out-Null;"
            "if($errors.Count){$errors|ForEach-Object{$_.Message};exit 1}"
        )
        result = _powershell("-Command", command)
        assert result.returncode == 0, result.stderr or result.stdout


def test_experiment_and_results_scripts_expose_active_run_set_options() -> None:
    python = PROJECT_ROOT / ".venv" / "Scripts" / "python.exe"
    for script in ("scripts/run_experiments.py", "scripts/build_results.py"):
        result = subprocess.run(
            [str(python), script, "--help"],
            cwd=PROJECT_ROOT,
            text=True,
            capture_output=True,
            check=False,
        )
        assert result.returncode == 0, result.stderr or result.stdout
        assert "--run-set-manifest" in result.stdout
    result = subprocess.run(
        [str(python), "scripts/build_results.py", "--help"],
        cwd=PROJECT_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    assert "--config" in result.stdout


def _free_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def test_start_app_refuses_to_borrow_an_occupied_port() -> None:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        api_port = int(listener.getsockname()[1])
        result = _powershell(
            "-File",
            str(PROJECT_ROOT / "start_app.ps1"),
            "-ApiPort",
            str(api_port),
            "-DashboardPort",
            str(_free_port()),
            timeout=30,
        )

    assert result.returncode != 0
    assert f"API port {api_port} is already in use" in (
        result.stdout + result.stderr
    )


def _copied_stop_script(tmp_path: Path) -> Path:
    script = tmp_path / "stop_app.ps1"
    shutil.copy2(PROJECT_ROOT / "stop_app.ps1", script)
    (tmp_path / "artifacts").mkdir()
    return script


def _process_identity(process_id: int) -> dict[str, str]:
    command = (
        f"$ProcessInfo=Get-CimInstance Win32_Process -Filter 'ProcessId = {process_id}';"
        "[ordered]@{"
        "command_line=([string]$ProcessInfo.CommandLine).Trim();"
        "creation_date=([DateTime]$ProcessInfo.CreationDate).ToUniversalTime().ToString('o')"
        "}|ConvertTo-Json -Compress"
    )
    result = _powershell("-Command", command, timeout=30)
    assert result.returncode == 0, result.stderr or result.stdout
    value = json.loads(result.stdout)
    assert isinstance(value, dict)
    return {str(key): str(item) for key, item in value.items()}


def test_stop_app_removes_a_stale_process_record_safely(tmp_path: Path) -> None:
    script = _copied_stop_script(tmp_path)
    record = tmp_path / "artifacts" / "app-processes.json"
    record.write_text(
        json.dumps({"api_pid": 999_999, "dashboard_pid": 999_998}),
        encoding="utf-8",
    )

    result = _powershell("-File", str(script), timeout=30)

    assert result.returncode == 0, result.stderr or result.stdout
    assert not record.exists()
    assert "stale" in result.stdout.lower()


def test_stop_app_refuses_a_foreign_recorded_process(tmp_path: Path) -> None:
    script = _copied_stop_script(tmp_path)
    sleeper = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(60)"],
        cwd=PROJECT_ROOT,
    )
    try:
        record = tmp_path / "artifacts" / "app-processes.json"
        record.write_text(
            json.dumps({"api_pid": sleeper.pid, "dashboard_pid": 999_998}),
            encoding="utf-8",
        )

        result = _powershell("-File", str(script), timeout=30)

        assert result.returncode != 0
        assert sleeper.poll() is None
        assert record.exists()
        assert "does not belong" in (result.stdout + result.stderr)
    finally:
        sleeper.terminate()
        sleeper.wait(timeout=10)


def test_stop_app_stops_only_verified_project_services(tmp_path: Path) -> None:
    script = _copied_stop_script(tmp_path)
    api = subprocess.Popen(
        [
            sys.executable,
            "-c",
            "import time; time.sleep(60)",
            str(tmp_path),
            "uvicorn",
            "latmove_tgn.api.app:create_app",
        ]
    )
    dashboard = subprocess.Popen(
        [
            sys.executable,
            "-c",
            "import time; time.sleep(60)",
            str(tmp_path / "dashboard"),
            "next",
            "--port",
            "3000",
        ]
    )
    try:
        time.sleep(0.2)
        api_identity = _process_identity(api.pid)
        dashboard_identity = _process_identity(dashboard.pid)
        record = tmp_path / "artifacts" / "app-processes.json"
        record.write_text(
            json.dumps(
                {
                    "api_pid": api.pid,
                    "api_command_line": api_identity["command_line"],
                    "api_creation_date": api_identity["creation_date"],
                    "dashboard_pid": dashboard.pid,
                    "dashboard_command_line": dashboard_identity["command_line"],
                    "dashboard_creation_date": dashboard_identity["creation_date"],
                }
            ),
            encoding="utf-8",
        )

        result = _powershell("-File", str(script), timeout=30)

        assert result.returncode == 0, result.stderr or result.stdout
        api.wait(timeout=10)
        dashboard.wait(timeout=10)
        assert not record.exists()
    finally:
        for process in (api, dashboard):
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=10)


def test_stop_app_stops_exact_api_child_without_project_path(
    tmp_path: Path,
) -> None:
    script = _copied_stop_script(tmp_path)
    api = subprocess.Popen(
        [
            sys.executable,
            "-c",
            "import time; time.sleep(60)",
            "uvicorn",
            "latmove_tgn.api.app:create_app",
        ]
    )
    try:
        time.sleep(0.2)
        identity = _process_identity(api.pid)
        record = tmp_path / "artifacts" / "app-processes.json"
        record.write_text(
            json.dumps(
                {
                    "api_pid": api.pid,
                    "api_command_line": identity["command_line"],
                    "api_creation_date": identity["creation_date"],
                    "dashboard_pid": 999_998,
                }
            ),
            encoding="utf-8",
        )

        result = _powershell("-File", str(script), timeout=30)

        assert result.returncode == 0, result.stderr or result.stdout
        api.wait(timeout=10)
        assert not record.exists()
    finally:
        if api.poll() is None:
            api.terminate()
            api.wait(timeout=10)


def _same_looking_api_process(tmp_path: Path) -> subprocess.Popen[bytes]:
    return subprocess.Popen(
        [
            sys.executable,
            "-c",
            "import time; time.sleep(60)",
            str(tmp_path),
            "uvicorn",
            "latmove_tgn.api.app:create_app",
        ]
    )


def test_stop_app_refuses_reused_pid_with_different_creation_identity(
    tmp_path: Path,
) -> None:
    script = _copied_stop_script(tmp_path)
    api = _same_looking_api_process(tmp_path)
    try:
        time.sleep(0.2)
        identity = _process_identity(api.pid)
        record = tmp_path / "artifacts" / "app-processes.json"
        record.write_text(
            json.dumps(
                {
                    "api_pid": api.pid,
                    "api_command_line": identity["command_line"],
                    "api_creation_date": "1900-01-01T00:00:00.0000000Z",
                    "dashboard_pid": 999_998,
                }
            ),
            encoding="utf-8",
        )

        result = _powershell("-File", str(script), timeout=30)

        assert result.returncode != 0
        assert api.poll() is None
        assert record.exists()
        assert "identity does not match" in (result.stdout + result.stderr)
    finally:
        api.terminate()
        api.wait(timeout=10)


def test_stop_app_refuses_mismatched_recorded_command_line(tmp_path: Path) -> None:
    script = _copied_stop_script(tmp_path)
    api = _same_looking_api_process(tmp_path)
    try:
        time.sleep(0.2)
        identity = _process_identity(api.pid)
        record = tmp_path / "artifacts" / "app-processes.json"
        record.write_text(
            json.dumps(
                {
                    "api_pid": api.pid,
                    "api_command_line": identity["command_line"] + " --different",
                    "api_creation_date": identity["creation_date"],
                    "dashboard_pid": 999_998,
                }
            ),
            encoding="utf-8",
        )

        result = _powershell("-File", str(script), timeout=30)

        assert result.returncode != 0
        assert api.poll() is None
        assert record.exists()
        assert "identity does not match" in (result.stdout + result.stderr)
    finally:
        api.terminate()
        api.wait(timeout=10)


def test_main_command_rebuilds_deleted_results_from_immutable_runs(
    tmp_path: Path,
) -> None:
    run_root = tmp_path / "runs"
    results = tmp_path / "results"
    base_arguments = (
        "-File",
        str(PROJECT_ROOT / "run_project.ps1"),
        "-Config",
        "configs/dev.yaml",
        "-SkipDownload",
        "-RunRoot",
        str(run_root),
        "-ResultsPath",
        str(results),
    )
    first = _powershell(*base_arguments, timeout=300)
    assert first.returncode == 0, first.stderr or first.stdout
    assert validate_results(results).passed
    run_ids = sorted(path.name for path in run_root.iterdir() if path.is_dir())
    assert len(run_ids) == 6
    active_run_set = run_root / "dev-active-run-set.json"
    assert active_run_set.is_file()

    shutil.rmtree(results)
    second = _powershell(*base_arguments, "-ReuseArtifacts", timeout=180)
    assert second.returncode == 0, second.stderr or second.stdout
    assert validate_results(results).passed
    assert run_ids == sorted(path.name for path in run_root.iterdir() if path.is_dir())

    active_run_set.unlink()
    missing_manifest = _powershell(*base_arguments, "-ReuseArtifacts", timeout=180)
    assert missing_manifest.returncode != 0
    assert "active run-set manifest" in (missing_manifest.stderr + missing_manifest.stdout)

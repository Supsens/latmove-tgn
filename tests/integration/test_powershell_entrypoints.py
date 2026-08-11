import shutil
import subprocess
from pathlib import Path

from latmove_tgn.reporting.validate import validate_results

PROJECT_ROOT = Path(__file__).resolve().parents[2]
ENTRYPOINTS = ("run_project.ps1", "start_app.ps1", "verify_project.ps1")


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

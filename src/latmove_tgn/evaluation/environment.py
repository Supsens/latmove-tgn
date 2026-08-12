"""Software, hardware, and revision provenance."""

import importlib.metadata
import os
import platform
import subprocess
import sys
from pathlib import Path

import torch


def git_revision(project_root: Path | None = None) -> str:
    result = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=project_root,
        check=False,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip() if result.returncode == 0 else "unavailable"


def environment_snapshot(
    project_root: Path | None = None,
    *,
    execution_device: str = "cpu",
) -> dict[str, object]:
    packages = (
        "duckdb",
        "fastapi",
        "numpy",
        "polars",
        "pyarrow",
        "scikit-learn",
        "torch",
        "torch-geometric",
        "xgboost",
    )
    versions = {}
    for package in packages:
        try:
            versions[package] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            versions[package] = "unavailable"
    return {
        "python": sys.version,
        "platform": platform.platform(),
        "processor": platform.processor(),
        "cpu_count": os.cpu_count(),
        # The current scorers execute on CPU. CUDA availability is host
        # capability, not evidence that a run actually used CUDA.
        "execution_device": execution_device,
        "cuda_available": torch.cuda.is_available(),
        "cuda_version": torch.version.cuda,
        "git_revision": git_revision(project_root),
        "packages": versions,
    }

"""Results package completeness and hash validation."""

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import cast

REQUIRED = {
    "README.md",
    "manifest.json",
    "dataset_statistics.csv",
    "summary.json",
    "summary.md",
    "limitations.md",
    "per_seed/metrics.csv",
    "tables/comparison.csv",
    "tables/comparison.md",
    "tables/comparison.tex",
    "tables/paper_comparison.csv",
    "tables/paper_comparison.md",
    "tables/paper_comparison.tex",
    "tables/path_metrics.csv",
    "figures/model_comparison.png",
    "figures/model_comparison.pdf",
    "figures/precision_recall.png",
    "figures/precision_recall.pdf",
    "figures/runtime_memory.png",
    "figures/runtime_memory.pdf",
    "figures/tgn_ablation.png",
    "figures/tgn_ablation.pdf",
}


@dataclass(frozen=True, slots=True)
class ResultsValidationReport:
    passed: bool
    errors: tuple[str, ...]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate_results(output_dir: Path) -> ResultsValidationReport:
    errors = []
    for relative in sorted(REQUIRED):
        path = output_dir / relative
        if not path.exists() or (path.is_file() and path.stat().st_size == 0):
            errors.append(f"missing or empty result artifact: {relative}")
    manifest_path = output_dir / "manifest.json"
    if manifest_path.exists():
        raw = json.loads(manifest_path.read_text(encoding="utf-8"))
        hashes = cast(dict[str, str], raw.get("artifact_hashes", {}))
        for relative, digest in hashes.items():
            path = output_dir / relative
            if not path.exists():
                errors.append(f"manifest artifact is missing: {relative}")
            elif _sha256(path) != digest:
                errors.append(f"result artifact hash mismatch: {relative}")
    return ResultsValidationReport(not errors, tuple(errors))

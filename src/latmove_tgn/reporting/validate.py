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
        try:
            raw = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            errors.append("results manifest is not valid JSON")
            raw = None
        raw_hashes = raw.get("artifact_hashes") if isinstance(raw, dict) else None
        if not isinstance(raw_hashes, dict) or any(
            not isinstance(relative, str) or not isinstance(digest, str)
            for relative, digest in raw_hashes.items()
        ):
            errors.append("results artifact_hashes must be a string map")
        else:
            hashes = cast(dict[str, str], raw_hashes)
            # The AuthChain experiment is reported in its own results
            # directory with a separate manifest, so the LANL package
            # inventory skips that subtree instead of flagging it.
            actual = {
                path.relative_to(output_dir).as_posix()
                for path in output_dir.rglob("*")
                if path.is_file()
                and path != manifest_path
                and path.relative_to(output_dir).as_posix() != "scenario"
                and not path.relative_to(output_dir).as_posix().startswith(
                    "scenario/"
                )
            }
            expected = set(hashes)
            missing_hashes = sorted(actual - expected)
            extra_hashes = sorted(expected - actual)
            if missing_hashes:
                errors.append(f"unhashed result artifacts: {missing_hashes}")
            if extra_hashes:
                errors.append(
                    f"hash entries without result artifacts: {extra_hashes}"
                )
            for relative in sorted(expected & actual):
                digest = hashes[relative]
                if len(digest) != 64 or any(
                    character not in "0123456789abcdefABCDEF"
                    for character in digest
                ):
                    errors.append(
                        f"result hash entry is empty or invalid: {relative}"
                    )
                elif _sha256(output_dir / relative) != digest.lower():
                    errors.append(f"result artifact hash mismatch: {relative}")
    return ResultsValidationReport(not errors, tuple(errors))

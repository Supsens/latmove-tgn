"""Package source/configuration only for a bounded cloud session; no experiments."""

import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


def package(output: Path):
    root = Path(__file__).resolve().parents[2]
    allowed = {".py", ".toml", ".lock", ".json", ".ts", ".tsx", ".css", ".md", ".sh",
               ".yaml", ".yml", ".xml", ".txt", ".csv", ".conf", ".tex", ".bib", ".ipynb"}
    excluded = {"node_modules", ".next", "__pycache__", ".git", "test-results",
                "playwright-report", "environment_snapshot"}
    paths = []
    for folder in ("src", "tests", "cloud/phase2", "cloud/star_v3", "dashboard",
                   "demo/live-lab", "docs/phase2", "third_party/tgn", "data/fixtures",
                   "paper/phase2", "runtime", "notebooks"):
        for path in (root / folder).rglob("*"):
            if (path.is_file() and not excluded.intersection(path.parts)
                    and (path.suffix in allowed or path.name == "Dockerfile")
                    and not path.name.startswith(".env")):
                paths.append(path)
    paths.extend(root / name for name in ("pyproject.toml", "uv.lock", "README.md"))
    output.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(output, "w", ZIP_DEFLATED) as archive:
        for path in sorted(set(paths)):
            archive.write(path, path.relative_to(root))
    receipt = {"file": str(output), "files": len(set(paths)),
               "sha256": hashlib.sha256(output.read_bytes()).hexdigest()}
    output.with_suffix(".json").write_text(json.dumps(receipt, indent=2))
    print(json.dumps(receipt))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    package(parser.parse_args().output)

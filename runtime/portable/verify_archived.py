"""Exercise resume/audit regressions using only the hash-pinned research source."""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from cloud.phase2.flow_continue import load_archived_runner  # noqa: E402


def verify(source, report):
    # Import the orchestration namespace first; its research imports are lazy.
    # load_archived_runner prepends archived src/root and rejects mixed imports.
    runner = load_archived_runner(source)
    if not Path(runner.__file__).resolve().is_relative_to(source.resolve()):
        raise ValueError("verification runner is not the archived implementation")
    import pytest

    return pytest.main([
        "-c", "/dev/null", "--noconftest", "--import-mode=importlib",
        str(ROOT / "tests/phase2/test_flow_resume.py"), "-q", "--junitxml", str(report),
    ])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    raise SystemExit(verify(args.source, args.report))

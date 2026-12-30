"""Verify the paper's compact portable evidence. Run with python -B checks.py."""
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib
import json
import shutil
import subprocess
import sys

BASE = Path(__file__).resolve().parent
EVIDENCE = BASE / "evidence"

def run(*args):
    checked = subprocess.run([sys.executable, "-B", *args], capture_output=True, text=True)
    if checked.returncode:
        sys.stderr.write(checked.stdout + checked.stderr)
        raise SystemExit(checked.returncode)
    return checked.stdout.strip()

def main():
    items = json.loads((EVIDENCE / "sources.json").read_bytes())
    for name, source in items.items():
        if hashlib.sha256((EVIDENCE / name).read_bytes()).hexdigest() != source["sha256"]:
            raise ValueError("Digest mismatch in " + name)
    print("Validated", len(items), "input digests.")
    print(run(EVIDENCE / "verify.py"))
    print(run(BASE / "sensitivity.py", "--check"))
    print(run(BASE / "follow.py", "--check"))
    with TemporaryDirectory() as temp:
        out = Path(temp)
        for name in items:
            if name.startswith("external_"):
                shutil.copyfile(EVIDENCE / name, out / name.removeprefix("external_"))
        print(run(out / "verify.py"))
        run(EVIDENCE / "report.py", "--directory", EVIDENCE, "--out", out)
        run(EVIDENCE / "context.py", "--portable", "--directory", EVIDENCE, "--out", out)
        print(run(BASE / "replay.py", out))
        files = ("models", "cells", "seeds", "families", "references", "context_cells",
                 "context_models", "identity_diagnostic", "capacity", "capacity_cells")
        for stem in files:
            name = stem + ".csv"
            if (out / name).read_bytes() != (EVIDENCE / name).read_bytes():
                raise ValueError("Replay did not reproduce " + name)
        print("Reproduced all", len(files), "family and sensitivity tables byte for byte.")

if __name__ == "__main__":
    main()


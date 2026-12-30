"""One command: acquire if absent, fit and evaluate locally, then typeset the addendum."""

import argparse
import subprocess
import sys
from pathlib import Path

from . import run
from .addendum import publish


def main():
    if any(flag in sys.argv[1:] for flag in ("--help", "-h")):
        run.main()
        return
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--cache", type=Path, default=run.CACHE)
    parser.add_argument("--out", type=Path, default=run.OUT)
    parser.add_argument("--reevaluate", type=Path)
    args, _ = parser.parse_known_args()
    if not (args.cache / "input.parquet").is_file():
        subprocess.run(
            [
                "uv",
                "tool",
                "run",
                "--with",
                "six",
                "--with",
                "pyarrow==25.0.1",
                "--with",
                "stream-unzip",
                "--from",
                "kaggle==2.2.5",
                "python",
                str(run.HERE / "acquire.py"),
                "--out-dir",
                str(args.cache),
            ],
            check=True,
        )
    run.main()
    if not args.reevaluate:
        publish(args.out.resolve())


if __name__ == "__main__":
    main()

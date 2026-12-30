"""Outer wall-clock limit, including setup, work and potentially stalled exports."""

import argparse
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from runtime.portable.session import provider  # noqa: E402


def supervise(arguments, minutes):
    provider()
    if not 30 <= minutes <= 180:
        raise ValueError("session minutes must be 30..180")
    process = subprocess.Popen(
        [sys.executable, str(Path(__file__).with_name("session.py")), *arguments],
        start_new_session=True,
    )
    try:
        return process.wait(timeout=minutes * 60)
    except subprocess.TimeoutExpired:
        print("Outer session limit reached; use the last committed snapshot, not partial files.",
              flush=True)
        return 124
    finally:
        # Kill the whole process group, including a blocked installer/trainer.
        try:
            os.killpg(process.pid, signal.SIGTERM)
            time.sleep(2)
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        process.wait()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--minutes", type=int, default=90)
    args, _ = parser.parse_known_args()
    raise SystemExit(supervise(sys.argv[1:], args.minutes))

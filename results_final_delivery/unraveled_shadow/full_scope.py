"""Future opt-in full-source follow-up; do not overwrite the partial release."""
import json
import time

from . import adapter, readout


def main():
    if time.time()<1795582800:
        raise SystemExit("Publisher rate limit: wait until 2026-11-25 05:00 UTC")
    target=adapter.PRIVATE/"full-scope-readout"
    if target.exists():
        raise SystemExit("Existing full follow-up output; refusing to replace it")
    intake=adapter.PRIVATE/"intake.json"
    if not intake.exists():
        adapter.prepare()
    data=json.loads(intake.read_bytes())
    if data["commit"]!=adapter.REF or sum(len(c["files"]) for c in data["cohorts"])!=14:
        raise ValueError("Full 14-source manifest required")
    readout.TARGET=target
    readout.evaluate(adapter.digest(intake.read_bytes()))


if __name__=="__main__":
    main()

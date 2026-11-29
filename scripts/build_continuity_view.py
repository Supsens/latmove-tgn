"""Build the self-contained archived authentication and continuity study from measured evidence."""

import base64
import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EDITION = ROOT / "delivery/continuity-edition"
TEMPLATE = ROOT / "packaging/continuity-edition"
CSV_INPUTS = (
    "lanl_summary", "lanl_shifts", "lanl_first_endpoint_sensitivity", "lanl_fallback",
    "synthetic_paired", "synthetic_budgets", "previous_misses", "previous_queue_composition",
)


def build(edition=EDITION):
    evidence = edition / "evidence"
    inputs = {}
    for name in CSV_INPUTS:
        with (evidence / f"{name}.csv").open(encoding="utf-8-sig", newline="") as src:
            inputs[name] = list(csv.DictReader(src))
        if not inputs[name]:
            raise ValueError(f"Empty study evidence: {name}")
    inputs["lanl_cases"] = json.loads((evidence / "lanl_cases.json").read_bytes())
    if not inputs["lanl_cases"]["cases"]:
        raise ValueError("No archived pairs in LANL study")
    script = (TEMPLATE / "study.js").read_text(encoding="utf-8")
    digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    page = (TEMPLATE / "study.html").read_text(encoding="utf-8")
    payload = json.dumps(inputs, ensure_ascii=True, separators=(",", ":")).replace("<", r"\u003c")
    page = page.replace("@@SCRIPT_HASH@@", digest).replace("@@SCRIPT@@", script)
    page = page.replace("@@DATA@@", payload)
    output = edition / "Tracepoint-Study.html"
    output.write_bytes(page.encode("utf-8"))
    print(output)


if __name__ == "__main__":
    build()


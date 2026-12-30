"""Build the integrated journal's offline workstation without changing archived editions."""
from pathlib import Path

from scripts.build_observed_view import build as build_view
from scripts.build_offline_tracepoint import build
from scripts.package_observed_edition import research_files


ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / "delivery/journal"


def files():
    for name, path in research_files():
        if name.startswith(("scripts/", "evidence/")):
            yield name, path
    yield "scripts/journal_rpc.py", ROOT/"packaging/journal/journal_rpc.py"
    yield "scripts/blind_pico_adapter.py", ROOT/"scripts/blind_pico_adapter.py"
    yield "README.md", ROOT/"packaging/journal/README.md"
    yield "delivery/journal/Tracepoint-Paths.html", DEST/"Tracepoint-Paths.html"
    for directory, names in {
        "journal_replication": ("protocol.json", "run.py", "verify_recording.py", "recording.zip",
                                "results/blocks.csv", "results/comparison.csv", "results/provenance.json"),
        "journal_external": ("README.md", "alibaba_rpc.py", "alibaba_rpc.json",
                             "alibaba_followup.py", "alibaba_followup.json", "alibaba_followup_protocol.json",
                             "alibaba_attrition.py", "alibaba_attrition.json", "pico_overlap.py", "pico_overlap.json"),
        "journal_windows_transfer": ("README.md", "audit.py", "captures.csv", "correlations.csv", "sources.json"),
        "journal_review_policy": ("evaluate.py", "results.json", "README.md"),
    }.items():
        for file in names:
            rel = "research/" + directory + "/" + file
            yield rel, ROOT/rel


if __name__ == "__main__":
    build_view(output=DEST/"Tracepoint-Paths.html")
    build(ROOT/".build/tracepoint-offline-wheels-v1", DEST/"Tracepoint-Journal-Windows.zip", extra_files=files())

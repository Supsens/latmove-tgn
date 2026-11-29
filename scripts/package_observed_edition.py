"""Build one Windows kit with the scored evidence and the isolated inference runtime."""
from pathlib import Path

from scripts.build_offline_tracepoint import build


ROOT = Path(__file__).resolve().parents[1]
EDITION = ROOT / "delivery/observed-edition"


def research_files():
    for name in ("README.md", "Tracepoint-Paper.pdf", "Tracepoint-LaTeX-Source.zip", "Tracepoint-Paths.html"):
        yield name, EDITION / name
    for suffix in ("", "-slow", "-confirm"):
        for prefix, names in (
            ("capture", ("metadata.json", "manifest.json", "passive.jsonl", "receipts.jsonl")),
            ("study", ("comparison.csv", "blocks.csv", "identity.csv", "paired.csv", "misses.csv",
                       "candidates.csv", "queues.csv", "seal.json", "summary.json")),
        ):
            for filename in names:
                name = f"evidence/{prefix}{suffix}/{filename}"
                yield name, EDITION / name
    for source in sorted((EDITION / "evidence/lanl").iterdir()):
        if source.is_file() and source.suffix in (".csv", ".json", ".md"):
            yield "evidence/lanl/" + source.name, source
    for plan in sorted((ROOT / "docs/superpowers/plans").glob("2026-11-28-observed-paths*.md")):
        yield "evidence/protocols/" + plan.name, plan
    for name in ("observed_lanl_coverage", "observed_lanl_replay"):
        yield f"scripts/{name}.py", ROOT / f"scripts/{name}.py"


if __name__ == "__main__":
    build(ROOT / ".build/tracepoint-offline-wheels-v1", ROOT / "delivery/Tracepoint-Observed-Paths.zip",
          extra_files=research_files())

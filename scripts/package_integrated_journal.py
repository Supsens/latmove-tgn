"""Assemble the combined journal manuscript and compile its released source archive."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

if __package__:
    from .nov29_paper import pack
    from .rebuild_research_paper import check_log
else:
    from nov29_paper import pack
    from rebuild_research_paper import check_log

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "paper/journal-integrated"
DELIVERY = ROOT / "delivery/journal"
EDITION = dt.date(2026, 11, 29)


def copy_evidence() -> None:
    entries = {}
    base = SOURCE / "evidence"

    def copy(project_dir: str, archive_dir: str, names: str) -> None:
        for name in names.split():
            origin = Path(project_dir, name)
            target = base / archive_dir / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / origin, target)
            entries[target.relative_to(base).as_posix()] = {
                "project_file": origin.as_posix(),
                "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
            }

    copy("paper/final/source/evidence", "historical",
         "canonical-summary.csv canonical-paired.json canonical-per-seed.csv")
    for directory, names in {
        "supervised_shadow": "comparison.csv", "lanl_flow": "matched_full.csv",
        "authchain": "heldout_techniques.csv", "authchain_path": "family_comparison.csv seed_cells.csv",
        "multisite": "ranking.csv",
    }.items():
        copy("delivery/results/" + directory, "historical/" + directory, names)
    copy("delivery/phase3/results/paths", "historical/paths",
         "waterfall.csv hop_waterfall.csv tcp_beam_audit.json")
    copy("delivery/phase3/results/prefix_ablation", "historical/prefix",
         "comparison.csv family_counts.csv receipt.json")
    copy("delivery/continuity-edition/evidence", "continuity",
         "synthetic_budgets.csv synthetic_paired.csv synthetic_receipt.json previous_misses.csv "
         "previous_queue_composition.csv lanl_summary.csv lanl_fallback.csv lanl_shifts.csv")
    observed = "delivery/observed-edition/evidence/"
    for group in ("study", "study-slow", "study-confirm"):
        copy(observed + group, "observed/" + group,
             "summary.json comparison.csv paired.csv identity.csv blocks.csv seal.json")
    for group in ("capture", "capture-slow", "capture-confirm"):
        copy(observed + group, "observed/" + group, "metadata.json manifest.json")
    copy(observed + "lanl", "observed/lanl",
         "summary.json terminals.csv intervals.csv replay_summary.json replay_windows.csv replay_receipt.json")
    copy("artifacts/observed-edition", "observed/fit", "development-receipt.json path-model.json")
    copy("delivery/observed-edition", "prototype", "workstation-verification.json")
    copy("delivery/journal", "journal-prototype", "workstation-verification.json")
    copy("research/journal_replication", "replication", "protocol.json")
    copy("research/journal_replication/results", "replication", "comparison.csv blocks.csv provenance.json")
    copy("research/journal_review_policy", "policy", "results.json README.md")
    copy("research/journal_external", "public", "alibaba_rpc.json alibaba_followup.json alibaba_followup_protocol.json "
         "alibaba_attrition.json pico_overlap.json README.md")
    copy("research/journal_windows_transfer", "windows", "captures.csv correlations.csv sources.json README.md")
    (base / "SOURCES.json").write_text(json.dumps(entries, indent=2, sort_keys=True) + "\n",
                                       encoding="utf-8", newline="\n")


def main() -> None:
    copy_evidence()
    subprocess.run([sys.executable, "make_exhibits.py", "--evidence", "evidence", "--out", "generated"],
                   cwd=SOURCE, check=True)
    subprocess.run([sys.executable, "make_validation_tables.py"], cwd=SOURCE, check=True)
    scratch = ROOT / ".build"
    scratch.mkdir(exist_ok=True)
    out = Path(tempfile.mkdtemp(prefix="integrated-journal-", dir=scratch))
    stage, extract = out / "source", out / "extracted"
    stage.mkdir()
    for name in ("main.tex", "foundations.tex", "path_results.tex", "prototype.tex", "discussion.tex",
                 "validation.tex", "references.bib", "make_exhibits.py", "make_validation_tables.py", "README.md"):
        shutil.copyfile(SOURCE / name, stage / name)
    for folder in ("generated", "figures", "evidence"):
        shutil.copytree(SOURCE / folder, stage / folder)
    archive = out / "Tracepoint-Journal-LaTeX.zip"
    pack(stage, archive, EDITION)
    with zipfile.ZipFile(archive) as package:
        if package.testzip():
            raise ValueError("Source ZIP failed CRC validation")
        package.extractall(extract)
    epoch = int(dt.datetime.combine(EDITION, dt.time(12, tzinfo=dt.timezone.utc)).timestamp())
    env = dict(os.environ, SOURCE_DATE_EPOCH=str(epoch), FORCE_SOURCE_DATE="1")
    latex = ["pdflatex", "-no-shell-escape", "-halt-on-error", "-interaction=nonstopmode", "main.tex"]
    for index, command in enumerate((latex, ["bibtex", "main"], latex, latex)):
        result = subprocess.run(command, cwd=extract, env=env, capture_output=True, text=True,
                                errors="replace", timeout=120)
        (out / f"pass-{index + 1}.txt").write_text(result.stdout + result.stderr, encoding="utf-8")
        if result.returncode or (command[0] == "bibtex" and "Warning--" in result.stdout):
            raise RuntimeError(f"Build failed in {out}: {result.stdout[-1600:]}")
    check_log((extract / "main.log").read_text(encoding="utf-8", errors="replace"))
    DELIVERY.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(extract / "main.pdf", DELIVERY / "Tracepoint-Journal-Paper.pdf")
    shutil.copyfile(archive, DELIVERY / archive.name)
    print(out)


if __name__ == "__main__":
    main()

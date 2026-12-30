"""Assemble a standalone Phase 3 LaTeX ZIP and compile it from a clean extraction."""
from __future__ import annotations

import argparse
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
    from . import nov29_paper_tables as tables
    from .rebuild_research_paper import AGGREGATES, check_log, inspect_pdf
else:
    import nov29_paper_tables as tables
    from rebuild_research_paper import AGGREGATES, check_log, inspect_pdf

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "paper/phase3/source"
HISTORICAL = ROOT / "paper/final/source"
PUBLIC = ROOT / "delivery/phase3"
ZIP = "Tracepoint-LaTeX-Source.zip"
PDF = "Tracepoint-Paper.pdf"

NEW_TEX = """
main.tex article-introduction.tex article-event-results.tex article-pico.tex
article-path-first.tex article-workstation.tex article-interpretation.tex article-discussion.tex
phase3-references.bib path-measurements.tex pilot-measurements.tex PAPER-README.md
""".split()
SUPPLEMENT = """
references.bib external-rows.tex tables-generated.tex analyst-tables-generated.tex
canonical-contrasts.pdf results.tex analyst-results.tex calibrated-fusion.tex
kev-proxy.tex external.tex supervised-shadow.tex multisite.tex scenario.tex
engineering.tex analyst-workflow.tex appendices.tex ARCHIVED-EVIDENCE.md EVIDENCE.md
verify_evidence.py
""".split()
BLIND = "results_final_delivery/blind_multihost_v1/"
PATH_RESULTS = "delivery/phase3/results/paths/"
PREFIX_RESULTS = "results_final_delivery/phase3_prefix/"
NEW_EVIDENCE = {
    "pico-coverage.json": "data/external/blind_pico/coverage.json",
    "pico-source-model-receipt.json": "results_final_delivery/multisite_fit_v1/multi_source/receipt.json",
    "pico-auth-comparison.csv": BLIND + "picodomain/comparison.csv",
    "pico-auth-rank-intervals.csv": BLIND + "picodomain/hop_ranks.csv",
    "pico-auth-prediction-receipt.json": BLIND + "picodomain/prediction_receipt.json",
    "pico-tcp-comparison.csv": BLIND + "picodomain_transport/comparison.csv",
    "pico-tcp-rank-intervals.csv": BLIND + "picodomain_transport/hop_ranks.csv",
    "pico-tcp-prediction-receipt.json": BLIND + "picodomain_transport/prediction_receipt.json",
    "pico-fixture-control.csv": BLIND + "authchain_v2_control/comparison.csv",
    "lmdg-label-inventory.json": "data/external/blind_public/label_inventory.json",
    "sim-one-screening.json": "data/external/blind_greg/eligibility.json",
    "musar-alert-screening.json": "configs/phase3/msas-screen.json",
    "phase3-path-comparison.csv": PATH_RESULTS + "comparison.csv",
    "phase3-path-hop-waterfall.csv": PATH_RESULTS + "hop_waterfall.csv",
    "phase3-path-waterfall.csv": PATH_RESULTS + "waterfall.csv",
    "phase3-path-workload.csv": PATH_RESULTS + "shift_workload.csv",
    "phase3-path-tcp-beam-audit.json": PATH_RESULTS + "tcp_beam_audit.json",
    "phase3-path-receipt.json": PATH_RESULTS + "analysis_receipt.json",
    "phase3-prefix-comparison.csv": PREFIX_RESULTS + "comparison.csv",
    "phase3-prefix-family-counts.csv": PREFIX_RESULTS + "family_counts.csv",
    "phase3-prefix-receipt.json": PREFIX_RESULTS + "receipt.json",
    "phase3-prefix-config.json": "configs/phase3/prefix-study.json",
    "pilot-verification.json": "delivery/phase3/pilot-verification.json",
    "spool-load-verification.json": "delivery/phase3/spool-load-verification.json",
}


def sha(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def read(path: Path) -> bytes:
    if not path.is_file() or path.resolve() != path.absolute():
        raise ValueError(f"Publication input missing or redirected: {path}")
    return path.read_bytes()


def stage(base: Path, date: dt.date, draft: bool) -> None:
    base.mkdir()
    (base / "evidence").mkdir()
    for name in NEW_TEX:
        (base / name).write_bytes(read(SOURCE / name))
    for name in SUPPLEMENT:
        (base / name).write_bytes(read(HISTORICAL / name))
    prior_methods = read(HISTORICAL / "front-and-methods.tex")
    split = prior_methods.index(rb"\section{Data, labels, and chronological alignment}")
    (base / "legacy-methods.tex").write_bytes(prior_methods[split:])
    (base / "nov29_paper_tables.py").write_bytes(read(ROOT / "scripts/nov29_paper_tables.py"))
    (base / "build-date.tex").write_text(f"\\newcommand{{\\paperdate}}{{{date.day} {date:%B %Y}}}\n",
                                       encoding="ascii", newline="\n")
    index = json.loads(read(HISTORICAL / "evidence-index.json"))
    index.update(schema="tracepoint-phase3-paper-aggregates/1",
                 scope="Reviewed aggregate-only sources, no row-level scores or raw telemetry.")
    for item in index["members"]:
        name, origin = item["name"], item["repository_path"]
        if name not in AGGREGATES or Path(origin).anchor or ".." in Path(origin).parts:
            raise ValueError(f"Historical aggregate is not allowlisted: {item}")
        copied, actual = read(HISTORICAL / "evidence" / name), read(ROOT / origin)
        if copied != actual or sha(copied) != item["sha256"]:
            raise ValueError(f"Historical publication evidence has drifted: {name}")
        (base / "evidence" / name).write_bytes(copied)
    for name, relative in NEW_EVIDENCE.items():
        payload = read(ROOT / relative)
        (base / "evidence" / name).write_bytes(payload)
        index["members"].append({"name": name, "repository_path": relative, "sha256": sha(payload)})
    pilot = json.loads((base / "evidence" / "pilot-verification.json").read_bytes())
    with (PUBLIC / "Tracepoint-Windows-x64.zip").open("rb") as handle:
        if hashlib.file_digest(handle, "sha256").hexdigest() != pilot["sha256"]:
            raise ValueError("Pilot QA receipt does not describe the final Windows archive.")
    load = json.loads((base / "evidence" / "spool-load-verification.json").read_bytes())
    if sha(read(ROOT / "scripts/tracepoint_pilot.py")) != load["pilot_module_sha256"]:
        raise ValueError("Synthetic backlog proof does not describe the current pilot source.")
    (base / "evidence-index.json").write_text(json.dumps(index, indent=2) + "\n",
                                            encoding="utf-8", newline="\n")
    (base / "phase3-tables.tex").write_bytes(tables.generate(base).encode("utf-8"))
    if draft:
        (base / "build-date.tex").write_text(
            f"\\newcommand{{\\paperdate}}{{{date.day} {date:%B %Y} (proof)}}\n",
            encoding="ascii", newline="\n")


def pack(staging: Path, archive: Path, date: dt.date) -> None:
    with zipfile.ZipFile(archive, "x") as file:
        for member in sorted(path for path in staging.rglob("*") if path.is_file()):
            name = member.relative_to(staging).as_posix()
            info = zipfile.ZipInfo(name, (date.year, date.month, date.day, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            file.writestr(info, member.read_bytes(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)


def build(out: Path | None, date: dt.date, draft: bool, publish: bool) -> Path:
    if out is None:
        scratch = ROOT / ".build"
        scratch.mkdir(exist_ok=True)
        out = Path(tempfile.mkdtemp(prefix="phase3-paper-", dir=scratch))
    else:
        out = out.resolve()
        if any(out.is_relative_to(ROOT / d) for d in ("paper", "delivery", "results_final_delivery")):
            raise ValueError("Use a new disposable output directory outside the publication trees.")
        out.mkdir(parents=True, exist_ok=False)
    tex, bib = (shutil.which(name) for name in ("pdflatex", "bibtex"))
    if not tex or not bib:
        raise ValueError("Install a TeX distribution with pdflatex and bibtex.")
    if draft and publish:
        raise ValueError("A draft cannot be promoted to the hand-in folder.")
    staging, isolated, archive = out / "stage", out / "extracted", out / ZIP
    stage(staging, date, draft)
    pack(staging, archive, date)
    with zipfile.ZipFile(archive) as packed:
        if packed.testzip() is not None:
            raise ValueError("Source archive CRC error")
        packed.extractall(isolated)  # All members were created from explicit project inputs above.
    epoch = int(dt.datetime.combine(date, dt.time(12, tzinfo=dt.timezone.utc)).timestamp())
    env = dict(os.environ, SOURCE_DATE_EPOCH=str(epoch), FORCE_SOURCE_DATE="1")

    def run(name: str, arguments: list[str]) -> str:
        completed = subprocess.run(arguments, cwd=isolated, env=env, text=True, errors="replace",
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120)
        (out / f"{name}.log").write_text(completed.stdout, encoding="utf-8")
        if completed.returncode:
            raise ValueError(f"{name} exited {completed.returncode}: {completed.stdout[-1500:]}")
        return completed.stdout

    run("verify-historical", [sys.executable, "-I", "-B", "verify_evidence.py", "--repository", str(ROOT)])
    run("verify-rendered-inputs", [sys.executable, "-I", "-B", "nov29_paper_tables.py", "--check"])
    latex = [tex, "-no-shell-escape", "-interaction=nonstopmode", "-halt-on-error", "main.tex"]
    run("latex-initial", latex)
    if "Warning--" in run("bibtex", [bib, "main"]):
        raise ValueError(f"BibTeX warning: {out / 'bibtex.log'}")
    run("latex-refs", latex)
    run("latex-final", latex)
    check_log((isolated / "main.log").read_text(errors="replace"))
    pdf = isolated / "main.pdf"
    pages = inspect_pdf(pdf)
    import pymupdf

    with pymupdf.open(pdf) as manuscript:
        first_supplement = next((page.number for page in manuscript
                                 if "Indexed supplement" in page.get_text()), None)
    if first_supplement is None or first_supplement < 15:
        raise ValueError(f"Main article must span at least 15 pages before the indexed supplement; "
                         f"found {first_supplement}.")
    shutil.copyfile(pdf, out / PDF)
    hashes = {name: sha((out / name).read_bytes()) for name in (PDF, ZIP)}
    receipt = {"schema": "tracepoint-phase3-paper-build/1", "revision_build_date": date.isoformat(),
               "draft": draft, "pages": pages, "main_article_pages": first_supplement, "sha256": hashes,
               "source_date_epoch": epoch, "evidence_index_sha256": sha((isolated / "evidence-index.json").read_bytes()),
               "checks": ["standalone ZIP extraction", "aggregate originals and table regeneration",
                          "BibTeX and three pdfLaTeX passes", "reference warnings and PDF text bounds"]}
    (out / "paper-build-receipt.json").write_text(json.dumps(receipt, indent=2) + "\n",
                                                encoding="utf-8", newline="\n")
    if publish:
        PUBLIC.mkdir(parents=True, exist_ok=True)
        for label in (PDF, ZIP, "paper-build-receipt.json"):
            shutil.copyfile(out / label, PUBLIC / label)
    print(f"{pages} pages compiled from the extracted archive at {out}")
    print(json.dumps(hashes, indent=2))
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, help="nonexistent scratch directory for proof and logs")
    ap.add_argument("--build-date", type=dt.date.fromisoformat,
                    help="date from a prior build receipt, for repeatability (default: actual local date)")
    ap.add_argument("--draft", action="store_true", help="mark a preliminary proof")
    ap.add_argument("--publish", action="store_true", help="copy verified build artifacts into delivery/phase3")
    opts = ap.parse_args()
    try:
        build(opts.out, opts.build_date or dt.date.today(), opts.draft, opts.publish)
    except (OSError, KeyError, ValueError, subprocess.TimeoutExpired) as exc:
        sys.exit(f"Phase 3 paper build stopped: {exc}")


if __name__ == "__main__":
    main()

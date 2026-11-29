"""Build and verify a fresh standalone copy of the editable Tracepoint paper."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "paper/final/source"
ZIP = "Tracepoint-LaTeX-Source.zip"
PDF = "Tracepoint-Research-Paper.pdf"
# Only these publication files and the indexed, vetted aggregate names can leave the source tree.
LAYOUT = """
analyst-results.tex analyst-tables-generated.tex analyst-workflow.tex appendices.tex
ARCHIVED-EVIDENCE.md calibrated-fusion.tex canonical-contrasts.pdf engineering.tex
evidence-index.json EVIDENCE.md external-rows.tex external.tex front-and-methods.tex
kev-proxy.tex main.tex make_figure.py README.md references.bib results.tex scenario.tex
systems-and-discussion.tex tables-generated.tex verify_evidence.py
supervised-shadow.tex multisite.tex
""".split()
AGGREGATES = set("""
supervised-shadow.csv fresh-corpus-ranking.csv fresh-corpus-coverage.csv
multisite-ranking.csv multisite-seeds.csv multisite-contrasts.csv multisite-chain.csv
authchain-index.csv canonical-paired.json canonical-per-seed.csv canonical-summary.csv
historical-seeds.csv historical-summary.csv kev-lanl-panel.csv kev-pilot.csv
lanl-flow-paired.csv lanl-flow-seed-coverage.csv lanl-full-seed42.csv lanl-kev-queue.csv
simulation-daily.csv simulation-full.csv simulation-kev-panel.csv
simulation-paired-day-sensitivity.csv small-rank-fusion.csv
score-fusion-coefficients.csv score-fusion-comparison.csv score-fusion-contrasts.csv
path-generalization-family.csv path-generalization-seeds.csv
""".split())


def pack(source: Path, target: Path) -> None:
    def read(name: str) -> bytes:
        path = source / name
        if path.resolve() != (source.resolve() / name) or not path.is_file():
            raise ValueError(f"Missing or redirected publication source: {name}")
        return path.read_bytes()

    data = {name: read(name) for name in LAYOUT}
    for member in json.loads(data["evidence-index.json"])["members"]:
        name = member["name"]
        rel = "evidence/" + name
        if name not in AGGREGATES or rel in data:
            raise ValueError(f"Duplicate or outside publication aggregate allowlist: {name}")
        origin = Path(member["repository_path"])
        if origin.anchor or ".." in origin.parts:
            raise ValueError(f"Expected repository-relative aggregate origin for {name}")
        data[rel] = read(rel)
        if hashlib.sha256(data[rel]).hexdigest() != member["sha256"]:
            raise ValueError(f"Aggregate digest mismatch: {name}")
    # Fixed name ordering, compression, timestamps, Unix origin and owner/mode;
    # do not serialize host path, local filesystem timestamps or user details.
    with zipfile.ZipFile(target, "x") as archive:
        for name, content in sorted(data.items()):
            info = zipfile.ZipInfo(name, (2026, 11, 24, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, content, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)


def check_log(log: str) -> None:
    problem = re.search(r"Overfull[^\n]*|undefined[^\n]*|Rerun to[^\n]*|LaTeX Warning[^\n]*|Fatal error[^\n]*", log, re.I)
    if problem:
        raise ValueError(f"Unacceptable final LaTeX log: {problem.group()}")


def inspect_pdf(path: Path) -> int:
    try:
        import pymupdf
    except ImportError as exc:
        raise ValueError("Install PyMuPDF into the Python environment used by this launcher for PDF validation.") from exc
    with pymupdf.open(path) as doc:
        if len(doc) < 15:
            raise ValueError(f"At least 15 pages required; found {len(doc)}")
        for page in doc:
            text = page.get_text()
            if re.search(r"\?\?|\[\?\]|\b(?:TODO|TBD|FIXME)\b", text, re.I):
                raise ValueError(f"Page {page.number+1}: unresolved reference or placeholder")
            # The default extractor omits off-page text, hiding the very overflow we check.
            words = page.get_text("words", clip=pymupdf.INFINITE_RECT(),
                                  flags=pymupdf.TEXTFLAGS_WORDS & ~pymupdf.TEXT_MEDIABOX_CLIP)
            if not words or any(not (0 <= w[0] < w[2] <= page.rect.width and
                                     0 <= w[1] < w[3] <= page.rect.height) for w in words):
                raise ValueError(f"Page {page.number+1}: blank or text outside page")
        return len(doc)


def build(out: Path | None = None) -> Path:
    if out is not None:
        out = out.resolve()
        if out.exists():
            raise ValueError(f"Output already exists: {out}. Choose a new directory.")
        if any(out.is_relative_to(ROOT / protected) for protected in ("paper/final", "results_final_delivery")):
            raise ValueError("Choose an output outside published paper and delivery directories.")
    tex, bib = (shutil.which(tool) for tool in ("pdflatex", "bibtex"))
    if not (tex and bib):
        missing = ", ".join(n for n, p in (("pdflatex", tex), ("bibtex", bib)) if not p)
        raise ValueError(f"Missing {missing} on PATH. Install MiKTeX or TeX Live with the paper's packages, then reopen the terminal.")
    if out is None:
        scratch = ROOT / ".build"
        scratch.mkdir(exist_ok=True)
        out = Path(tempfile.mkdtemp(prefix="paper-rebuild-", dir=scratch))
    else:
        out.mkdir(parents=True, exist_ok=False)
    print(f"Building in {out}", flush=True)
    work = out / "work"
    work.mkdir()
    archive, isolated = work / ZIP, work / "extracted"
    pack(SOURCE, archive)
    with zipfile.ZipFile(archive) as z:
        if z.testzip() is not None:
            raise ValueError("Archive CRC error")
        z.extractall(isolated)  # all names came from pack's explicit allowlists
    env = dict(os.environ, SOURCE_DATE_EPOCH="1795521600", FORCE_SOURCE_DATE="1")

    def run(name: str, args: list[str]) -> str:
        print(f"  {name}", flush=True)
        p = subprocess.run(args, cwd=isolated, env=env, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, text=True, errors="replace")
        (work / f"{name}.log").write_text(p.stdout, encoding="utf-8")
        if p.returncode:
            raise ValueError(f"{name} exited {p.returncode}; see {work / (name + '.log')}\n{p.stdout[-1500:]}")
        return p.stdout

    run("verify-packaged", [sys.executable, "-I", "-B", "verify_evidence.py"])
    run("verify-originals", [sys.executable, "-I", "-B", "verify_evidence.py", "--repository", str(ROOT)])
    latex = [tex, "-no-shell-escape", "-interaction=nonstopmode", "-halt-on-error", "main.tex"]
    run("latex-1", latex)
    biblog = run("bibliography", [bib, "main"])
    if "Warning--" in biblog:
        raise ValueError(f"BibTeX warning; see {work / 'bibliography.log'}")
    run("latex-2", latex)
    run("latex-3", latex)
    check_log((isolated / "main.log").read_text(errors="replace"))
    pages = inspect_pdf(isolated / "main.pdf")
    # The two deliverable filenames only appear after the freshly extracted build passed.
    for source, name in ((isolated / "main.pdf", PDF), (archive, ZIP)):
        shutil.copyfile(source, out / name)
    hashes = {name: hashlib.sha256((out / name).read_bytes()).hexdigest() for name in (PDF, ZIP)}
    receipt = {"schema": "tracepoint-paper-build/v1", "pages": pages, "sha256": hashes}
    (out / "build-receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(f"{pages} pages; output folder: {out}")
    for name, digest in hashes.items():
        print(f"  {digest}  {name}")
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="new, nonexistent output folder (default: .build/paper-rebuild-*)")
    try:
        build(parser.parse_args().out)
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as exc:
        sys.exit(f"Paper rebuild stopped: {exc}")

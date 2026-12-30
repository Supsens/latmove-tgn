"""Build the signed-off article exhibits, source archive and standalone PDF."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

import pymupdf

from exhibits import DIAGNOSTICS, generate

SOURCE = Path(__file__).resolve().parent
RELEASE = SOURCE.parents[1] / "delivery/review-edition"
BUILD_ENV = {**os.environ, "SOURCE_DATE_EPOCH": "1795867200", "FORCE_SOURCE_DATE": "1"}
ARTICLE_FILES = ("main.tex", "README.md", "exhibits.py", "seed-results.pdf",
                 "budget-results.pdf", "measurements.tex")


def build(evidence, output):
    output.mkdir(parents=True, exist_ok=True)
    generate(evidence / "prefix_budgets.csv", SOURCE)
    with TemporaryDirectory() as scratch:
        stage = Path(scratch)
        archive = stage / "Tracepoint-LaTeX-Source.zip"
        inputs = [SOURCE / name for name in ARTICLE_FILES]
        inputs.extend([evidence / "prefix_budgets.csv", evidence / DIAGNOSTICS])
        with ZipFile(archive, "w") as pack:
            for path in inputs:
                entry = ZipInfo(path.name, (2026, 11, 28, 12, 0, 0))
                pack.writestr(entry, path.read_bytes(), compress_type=ZIP_DEFLATED)
        extracted = stage / "source"
        with ZipFile(archive) as pack:
            pack.extractall(extracted)
        for _ in range(2):
            run = subprocess.run(["pdflatex", "-halt-on-error", "-interaction=nonstopmode", "main.tex"],
                                 cwd=extracted, env=BUILD_ENV, capture_output=True)
            if run.returncode:
                raise RuntimeError(run.stdout.decode(errors="replace")[-3000:])
        log = (extracted / "main.log").read_text(encoding="latin1")
        if "Overfull " in log or "LaTeX Warning:" in log:
            raise ValueError("Article contains an overflow or unresolved LaTeX warning")
        pdf = extracted / "main.pdf"
        with pymupdf.open(pdf) as document:
            if len(document) != 5:
                raise ValueError(f"Article has {len(document)} pages; expected five")
            for page in document:
                if any(not page.rect.contains(pymupdf.Rect(w[:4])) for w in page.get_text("words")):
                    raise ValueError(f"Article text exceeds page {page.number + 1}")
        shutil.copyfile(pdf, output / "Tracepoint-Paper.pdf")
        shutil.copyfile(archive, output / archive.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, default=RELEASE / "evidence")
    parser.add_argument("--out", type=Path, default=RELEASE)
    args = parser.parse_args()
    build(args.evidence, args.out)

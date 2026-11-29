"""Generate the article from its measured inputs and compile the extracted source kit."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

import pymupdf
from exhibits import generate, SUFFIXES


SOURCE = Path(__file__).resolve().parent
EDITION = SOURCE.parents[1] / "delivery/observed-edition"
ENV = dict(os.environ, SOURCE_DATE_EPOCH="1795867200", FORCE_SOURCE_DATE="1")


def build(evidence, output):
    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        generate(evidence, work)
        sources = {name: SOURCE / name for name in ("main.tex", "README.md", "exhibits.py")}
        for name in ("numbers.tex", "enterprise.tex", "budgets.pdf"):
            sources[name] = work / name
        for suffix in SUFFIXES.values():
            for prefix, files in (("capture", ["metadata.json"]), ("study", ["summary.json","comparison.csv",
                                                              "identity.csv","paired.csv","seal.json"])):
                for name in files:
                    relative = f"{prefix}{suffix}/{name}"
                    sources["evidence/" + relative] = evidence / relative
        for name in ("summary.json", "replay_summary.json", "intervals.csv", "terminals.csv"):
            sources["evidence/lanl/" + name] = evidence / "lanl" / name
        archive = work / "Tracepoint-LaTeX-Source.zip"
        with ZipFile(archive, "x") as kit:
            for name, source in sorted(sources.items()):
                info = ZipInfo(name, (2026, 11, 28, 0, 0, 0))
                info.create_system = 0
                kit.writestr(info, source.read_bytes(), compress_type=ZIP_DEFLATED)
        extracted = work / "article"
        with ZipFile(archive) as kit:
            kit.extractall(extracted)
        for _ in range(2):
            result = subprocess.run(["pdflatex","-halt-on-error","-interaction=nonstopmode","main.tex"],
                                    env=ENV, cwd=extracted, capture_output=True)
            if result.returncode:
                raise ValueError(result.stdout.decode(errors="replace")[-2200:])
        log = (extracted / "main.log").read_text(encoding="latin1")
        warnings = [line for line in log.splitlines() if "LaTeX Warning:" in line or "Overfull " in line]
        if warnings:
            raise ValueError("\n".join(warnings))
        article = extracted / "main.pdf"
        with pymupdf.open(article) as pdf:
            if len(pdf) != 7:
                raise ValueError(f"Article length changed to {len(pdf)} pages")
            for page in pdf:
                words = page.get_text("words")
                if len(words) < 100 or not all(page.rect.contains(pymupdf.Rect(w[:4])) for w in words):
                    raise ValueError(f"Review layout on page {page.number+1}")
        shutil.copyfile(article, output / "Tracepoint-Paper.pdf")
        shutil.copyfile(archive, output / archive.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, default=EDITION/"evidence")
    parser.add_argument("--out", type=Path, default=EDITION)
    args = parser.parse_args()
    build(args.evidence, args.out)

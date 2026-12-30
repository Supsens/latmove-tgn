"""Build and verify the standalone continuity manuscript from an extracted source ZIP."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

import pymupdf
from exhibits import generate


SOURCE = Path(__file__).resolve().parent
EDITION = SOURCE.parents[1] / "delivery/continuity-edition"
TABLES = ("previous_misses", "previous_queue_composition", "synthetic_budgets", "synthetic_paired",
          "lanl_summary", "lanl_terminal_ap", "lanl_first_endpoint_sensitivity", "lanl_fallback")
ENV = {**os.environ, "SOURCE_DATE_EPOCH":"1795867200", "FORCE_SOURCE_DATE":"1"}


def build(out, evidence):
    out.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        generate(evidence, work)
        inputs = {n: SOURCE/n for n in ("main.tex","README.md","exhibits.py")}
        inputs.update({n:work/n for n in ("measurements.tex","fresh-draws.pdf","fallback.tex")})
        inputs.update({f"evidence/{n}.csv":evidence/f"{n}.csv" for n in TABLES})
        zip_path = work/"Tracepoint-LaTeX-Source.zip"
        with ZipFile(zip_path,"x") as archive:
            for name,path in sorted(inputs.items()):
                info = ZipInfo(name,(2026,11,28,0,0,0))
                info.create_system=0
                archive.writestr(info,path.read_bytes(),compress_type=ZIP_DEFLATED)
        extracted=work/"source"
        with ZipFile(zip_path) as archive:
            archive.extractall(extracted)
        for _ in range(2):
            run=subprocess.run(["pdflatex","-halt-on-error","-interaction=nonstopmode","main.tex"],
                               cwd=extracted,env=ENV,capture_output=True)
            if run.returncode:
                raise RuntimeError(run.stdout.decode(errors="replace")[-3500:])
        log=(extracted/"main.log").read_text(encoding="latin1")
        warnings=[line for line in log.splitlines() if "Overfull " in line or "LaTeX Warning:" in line]
        if warnings:
            raise ValueError("\n".join(warnings))
        pdf=extracted/"main.pdf"
        with pymupdf.open(pdf) as document:
            if len(document)!=6:
                raise ValueError(f"Expected six article pages, got {len(document)}")
            for page in document:
                if len(page.get_text("words")) < 100 or any(not page.rect.contains(pymupdf.Rect(w[:4])) for w in page.get_text("words")):
                    raise ValueError(f"Check article page {page.number+1}")
        shutil.copyfile(pdf,out/"Tracepoint-Paper.pdf")
        shutil.copyfile(zip_path,out/zip_path.name)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,default=EDITION)
    parser.add_argument("--evidence",type=Path,default=EDITION/"evidence")
    args=parser.parse_args()
    build(args.out,args.evidence)

# Rebuild the research paper without replacing a release

From the project root, double-click **Rebuild-Research-Paper.cmd**, or run:

```powershell
.\Rebuild-Research-Paper.cmd --out ".build\paper-review-01"
```

Choose a directory that does **not** already exist. Without `--out`, each run gets its own `.build/paper-rebuild-*` directory. The command never publishes over the current paper. On success, the chosen folder contains:

- `Tracepoint-Research-Paper.pdf` — the compiled manuscript.
- `Tracepoint-LaTeX-Source.zip` — editable LaTeX, bibliography, figure, and the indexed aggregate evidence. Extract it anywhere and follow its README to edit or compile.
- `build-receipt.json` — page count and SHA-256 fingerprints of those two files. Per-stage logs and the extracted build remain in `work/`.

The launcher uses the project Python environment (`.venv`, Python 3.11+ and PyMuPDF) and needs `pdflatex` and `bibtex` on PATH. Install MiKTeX or TeX Live with the manuscript's packages before an offline build. On other platforms, use `python scripts/rebuild_research_paper.py --out NEW_DIRECTORY` with equivalent dependencies.

It starts with `paper/final/source`, not a previous build. Only explicitly allowed publication filenames and indexed aggregate files enter the ZIP; private event rows, model checkpoints and unrelated files do not. The ZIP is rebuilt in sorted order with fixed timestamps and permissions. From a fresh extraction, the launcher checks the bundled evidence, checks it against repository originals, and runs pdfLaTeX, BibTeX and pdfLaTeX twice. Bibliography warnings, unresolved references, overfull boxes, off-page text, blank pages and manuscripts shorter than 15 pages stop the build before the top-level deliverables are published. Failure logs are retained; use another fresh directory after fixing the source.

For release review, open the new PDF, confirm tables and figures visually, and compare the two output files' hashes with the new receipt. Promoting them into `paper/final` is a separate manual decision. This checks the manuscript and its aggregate evidence; it does not rerun experiments.

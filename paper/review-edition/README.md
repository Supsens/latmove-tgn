# Rebuilding the article

Extract all files from the source archive into one directory. Run pdflatex on main.tex twice there. The two vector figures, generated measurements and bibliography are included. No network or training data is required to typeset the paper.

To regenerate the figures and numerical paragraphs from the two included CSVs, run python exhibits.py prefix_budgets.csv in the extracted directory. This step uses Python 3.11 and Matplotlib. In the full project the canonical CSV is delivery/review-edition/evidence/prefix_budgets.csv. The adjacent replication_receipt.json records input and model fingerprints. The original study protocol is configs/phase3/prefix-study.json. Figure 1 and the paired summary exclude the 2027 reproducibility anchor.

The older complete-route results on page 5 come from delivery/phase3/results/paths/waterfall.csv in the full project. The local workstation example is an archived LANL demonstration. Neither enters the eight-draw prefix comparison.

From the full checkout, rebuild the reviewed PDF and source archive with
```powershell
.venv/Scripts/python paper/review-edition/build.py
```
The script regenerates the exhibits, compiles twice from a fresh source ZIP extraction, checks page count, text bounds and LaTeX warnings, and writes both outputs to delivery/review-edition. The paired_prefix_diagnostics.csv table contains the post hoc overlap and route-representative counts.

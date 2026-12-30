# STAR-TGN Hybrid research draft

This is an implementation manuscript and **partial-results draft**, dated 6 November 2026. It is not ready to submit as a completed empirical study. The final LANL/flow matrix, second synthetic background, paired inference, and consistent official-reference provenance still need completion. The first new synthetic background does not establish STAR superiority.

- `main.tex` and `references.bib`: editable IEEE conference-style manuscript.
- `main.pdf`: rendered manuscript.
- `supplement.tex` / `supplement.pdf`: protocol, commands, provenance, and completion checklist.
- `preliminary_table.csv` and `preliminary_table_provenance.json`: aggregate of saved first-background run manifests, including source manifest hashes. No laptop training was used to create the table.
- `evidence/`: completed cloud analysis snapshot, including paired intervals and regenerated per-seed metrics. This is partial evidence, not the final matrix. All four first-background hybrid-minus-mean AP intervals include zero; both methods have zero mean recall at the declared operating point in these runs.

Build with XeLaTeX and the Times New Roman, Arial, and Consolas fonts (available on this Windows host):

```powershell
xelatex -interaction=nonstopmode -halt-on-error main.tex
bibtex main
xelatex -interaction=nonstopmode -halt-on-error main.tex
xelatex -interaction=nonstopmode -halt-on-error main.tex
xelatex -interaction=nonstopmode -halt-on-error supplement.tex
xelatex -interaction=nonstopmode -halt-on-error supplement.tex
```

The architecture is native TikZ and editable. The original project manuscript under `docs/manuscript` is preserved. Author identities and the approved project title are retained; no contribution, signature, certification, or guide designation is invented.

Final result tables should be sourced from cloud `results/008-analysis/` after completed runs are verified. Preserve the exploratory nature of multiple comparisons and the runtime/memory measurement limitations. Never substitute a hoped-for model ranking for measured results.

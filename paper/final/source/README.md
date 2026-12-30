# Temporal Graph Neural Networks for Lateral Entry Attacks and Path Detection and Generalization to Unseen Attacks

An empirical evaluation of authentication-event ranking and analyst review.

The two-publisher experiment is in `multisite.tex`. Its per-arm, per-seed, paired-contrast and chain-coverage evidence is included in `evidence/multisite-*.csv`. The RBA account-takeover and IP-reputation targets share events but are not the same outcome.

The supervised-neighborhood study is in `supervised-shadow.tex`. Its five matched models were frozen on LANL before independent-source testing. The editable evidence includes `evidence/supervised-shadow.csv`, `evidence/fresh-corpus-ranking.csv` and `evidence/fresh-corpus-coverage.csv`. Blank ranks indicate an ineligible target, not a score of zero. Compilation does not require downloading the original public logs.

This is the editable source of the Tracepoint research manuscript. The original author byline is retained from the project manuscript. Venue, author disclosures and submission approval belong to the authors.

## Build without project data

Extract the archive into a new directory. With a standard TeX distribution (MiKTeX or TeX Live) installed, run these commands there:

```sh
pdflatex -interaction=nonstopmode -halt-on-error main.tex
bibtex main
pdflatex -interaction=nonstopmode -halt-on-error main.tex
pdflatex -interaction=nonstopmode -halt-on-error main.tex
```

Open `main.pdf`. The bibliography, generated TeX tables, and vector figure are included. No Python, model weights, network connection, training data or private notebook account is required to compile once the TeX packages are available. The optional `make_figure.py` rebuilds the canonical figure from the two included evidence files using Python and Matplotlib.

## Navigating the source

- `front-and-methods.tex`: authors, abstract, design, data, model definitions, thresholds and streaming-service architecture.
- `results.tex`, `analyst-results.tex`, `calibrated-fusion.tex`: canonical and flow ablations, historical comparison, corrected features, rank fusion and validation-calibrated fusion.
- `kev-proxy.tex`, `external.tex`: matched-information controls, population definitions and independent-publisher simulation. `scenario.tex` separately examines the project's own family holdouts and path recovery.
- `engineering.tex`, `analyst-workflow.tex`, `systems-and-discussion.tex`: historical integration measurements, current Tracepoint case review and conclusions.
- `appendices.tex`, `references.bib`: seed-level results, workload sensitivity, reproducibility and primary sources.
- `EVIDENCE.md`: guide to the final edition and its study boundaries. `ARCHIVED-EVIDENCE.md` documents the earlier analyst-edition inputs and old rebuild commands, not how to build this edition.

The source archive is self-contained for publication layout, not for refitting models. It does not redistribute private event streams, weights, notebooks or credentials.

## Optional aggregate checks

Run `python verify_evidence.py` to check the SHA-256 digests and population accounting of the bundled aggregate tables. If the original project is available, add `--repository PATH` to verify its corresponding bytes as well. This is a lightweight publication check, not a rerun of the models. The project-level offline verifier checks prediction alignment and the matched LANL panel against the archived raw inputs.
- `calibrated-fusion.tex` distinguishes the fixed percentile average from four learned logistic heads. The matched controls and coefficients are in `evidence/score-fusion-*.csv`. STAR-TGN Hybrid v3 is the separate frozen attention-TGN/GRU experiment in `results.tex`.

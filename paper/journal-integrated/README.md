# Tracepoint journal manuscript

## Edit and compile

Upload this ZIP as a new Overleaf project. Select `main.tex` as the main document and pdfLaTeX as the compiler. Recompile after editing.

For a local build, extract the entire ZIP, open a terminal in the folder containing `main.tex`, and run:

```sh
latexmk -pdf main.tex
```

Alternatively, run `pdflatex main.tex`, `bibtex main`, and then `pdflatex main.tex` twice. The resulting document is `main.pdf`. The normal LaTeX build uses the included figures and tables and works offline.

| To change | Edit |
| --- | --- |
| Title, authors, affiliation, abstract, introduction, acknowledgments or disclosure | `main.tex` |
| Model design, individual sign-in results, family holdouts or complete routes | `foundations.tex` |
| Synthetic queues, verified transactions, enterprise observations or figure captions | `path_results.tex` |
| Prospective replication, Windows corroboration and independent production-call transfer | `validation.tex`, `make_validation_tables.py` |
| Workstation, screenshots, offline scorer or case walkthrough | `prototype.tex`, `figures/` |
| Interpretation, limitations or conclusion | `discussion.tex` |
| Literature cited | `references.bib` |
| Computed path table values and review-budget chart | `make_exhibits.py`, `evidence/` |

## Check the results behind the figures

The CSV and JSON files under `evidence/` are a compact snapshot of the analyses. The index `evidence/SOURCES.json` gives each original project path and SHA-256. Edit historical event and family tables in `foundations.tex`. The other tables read `generated/path-numbers.tex` and `generated/validation-numbers.tex`. The review-budget and cross-workload figures are vector PDFs. Both workstation screenshots are PNGs from the running prototype.

To recreate the computed tables and both vector figures, use Python 3 with Matplotlib installed.

```sh
python make_exhibits.py --evidence evidence --out generated
python make_validation_tables.py --evidence evidence --out generated
```

Use the evidence that matches the endpoint. LANL tags identify events. AuthChain references identify simulated event sequences. Application completion receipts verify two-event business transactions. The Alibaba hierarchy independently identifies a direct parent service call. The Windows GUID audit measures corroboration of a single sign-in. Only the first two events of a verified transaction or direct parent-child call are counted as exact pair recovery in the corresponding study.

The separate Windows prototype distribution includes the scorer, full controlled captures, and per-candidate ledgers. This archive contains everything needed to edit and compile the manuscript. Its single-column article layout can be adapted to the journal you select.

# Tracepoint Phase 3 paper: build and evidence

This is the venue-neutral Phase 3 manuscript and its indexed supplement. The date on its title page is the actual revision build date, not a submission date or approval. The previous canonical manuscript is unchanged. This archive contains editable LaTeX, one prior aggregate figure, and indexed aggregate evidence; no raw log, row-level score, model checkpoint, private case journal, or credential is needed to compile it.

## From this extracted directory

Requires a TeX distribution with `pdflatex` and `bibtex` (MiKTeX or TeX Live) and standard packages: `geometry`, `amsmath`, `booktabs`, `tabularx`, `array`, `xcolor`, `fancyhdr`, `microtype`, `graphicx`, and `hyperref`. `lmodern` is used when installed. Python 3.10+ is optional for regenerating and checking tables.

```text
python -I -B verify_evidence.py
python -I -B nov29_paper_tables.py --check
pdflatex -no-shell-escape -interaction=nonstopmode -halt-on-error main.tex
bibtex main
pdflatex -no-shell-escape -interaction=nonstopmode -halt-on-error main.tex
pdflatex -no-shell-escape -interaction=nonstopmode -halt-on-error main.tex
```

`nov29_paper_tables.py --write` regenerates the Phase 3 main-article tables from the indexed data. `evidence-index.json` gives full SHA-256 identities and defines the original repository paths. To verify against a research checkout as well as the copies in this archive, use `verify_evidence.py --repository <checkout>`. The historical text and tables were carried over from the prior verified edition; read `EVIDENCE.md` and `ARCHIVED-EVIDENCE.md` for the underlying preparation, scores, seeds, and archived system checks. Their historical build instructions refer to the previous manuscript, not this main file.

## From the authorized research checkout

1. **Publishable manuscript:** `python -m scripts.nov29_paper --out .build/phase3-proof-new` assembles this archive and compiles it from scratch. Use `--build-date YYYY-MM-DD` with the date in the release receipt to reproduce an earlier edition. Reproducible ZIP ordering, metadata and PDF date assume the same sources and TeX installation.
2. **Results from retained scores:** `python -m scripts.nov29_paths_predict --out .build/path-scores-new` and `python -m scripts.nov29_paths_evaluate --predictions .build/path-scores-new --out .build/path-report-new` rebuild the path-first diagnostic. The separate evaluation verifies the prediction seal before opening historical references. The retained Parquet and truth-audit files live in the research checkout, not this archive.
3. **Public raw input and frozen event weights:** `Rebuild-Blind-Multihost.cmd --out .build/pico-event-new` reconstructs the historical event scores, both PicoDomain queues and the AuthChain future control. The Windows launcher fetches the pinned publisher files only if missing, verifies hashes and loads the existing multi-source bundle. It does not retrain or touch the legacy publications. Network access is needed only if dependencies or pinned sources are missing.
4. **Exploratory synthetic path-head fit:** `python -m scripts.phase3_prefix_study --out .build/prefix-new` trains both fixed CPU heads from the registered synthetic data and frozen historical event weights. It does not certify pretraining family exclusion. This is not a workstation setup requirement.
5. **Historical multi-source event training:** `python -m scripts.multisite_training --out .build/multisite-fit-new` requires both authorized prepared development inputs, the repository environment and the runtime described by its receipts. It fits new outputs, rather than verifying or replacing the frozen predictions. See the original experiment receipts named in the evidence files; hardware, versions or numerics can alter a new fit. Source availability and terms remain under the publishers' control.
6. **Workstation verification:** On Windows with the repository QA dependencies, reproduce the clean synthetic walkthrough with `python -m scripts.verify_tracepoint_pilot --receipt .build/pilot-qa-new.json`, and the separate accelerated spool workload with `python -m scripts.phase3_spool_drill --out .build/spool-drill-new.json`. Those are new measurements; timings are not expected to reproduce byte-for-byte.

### Evidence reading guide

| Indexed evidence | Purpose and scope |
|---|---|
| `supervised-shadow.csv`, `lanl-full-seed42.csv`, `multisite-ranking.csv`, `multisite-chain.csv` | Matched LANL event arms and the separate broader tree; event AP, prevalence and queue counts. Different anchors and labels across cohorts. |
| `pico-coverage.json`, `pico-*-comparison.csv`, `pico-*-rank-intervals.csv`, `pico-*-prediction-receipt.json`, `pico-source-model-receipt.json` | Independent operator workbook timing, evidence coverage, frozen model/input digests and realized retrospective case workload. TCP and NTLM represent the same campaign, with only host/time matching. |
| `phase3-path-*.csv`, `phase3-path-*-audit.json`, `phase3-path-receipt.json` | Path-first observation ceiling, candidate loss, rank and review; route/shift budget and tie ledger. Contains no raw observation rows. |
| `phase3-prefix-*.csv`, `phase3-prefix-config.json`, `phase3-prefix-receipt.json` | Matched synthetic exact two-hop prefix labels, family counts, fixed configuration and digests. Not the full path endpoint. |
| `lmdg-label-inventory.json`, `sim-one-screening.json`, `musar-alert-screening.json` | Eligibility screens, not scored evaluations. |
| `pilot-verification.json`, `spool-load-verification.json` | Clean offline ZIP and browser QA plus a separate in-process backlog drill: fixture outcomes, single-sample timings, digest and environment. Neither a paced sustained load nor a field trial. |
| Prior supplement and its aggregate CSVs | Earlier canonical ablations, variants, seeds, Kev panels, public corpora and local prototypes. Do not assume later service measurements were obtained there or vice versa. |

## Attribution and redistribution

The paper and new aggregate analyses are authored project material supplied for assessment; no broad public redistribution license is asserted here. Author/guide and institutional approval, where required, remain separate from delivery. PicoDomain is a published laboratory dataset; this archive cites its pinned revision and SHA-256 identifiers and does not redistribute the workbook or Zeek logs or assert a blanket license for them. LANL and the cited simulation publishers control their original data; consult the original terms before obtaining or redistributing them. LMDG is published under the Open Government Licence - Canada. The RBA publisher licenses its source dataset under CC BY 4.0 (Wiefling, Jørgensen, Thunem and Lo Iacono, DOI 10.1145/3546069). Neither dataset is bundled. Sources marked ineligible, unknown, partial, or index-only are documented as such. Private customer input, independently verified operational truth, and production system outcomes are not available in this publication.

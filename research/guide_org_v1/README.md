# Microsoft GUIDE: can a graph help analysts at a new organization?

This local, retrospective study ranks **already grouped security incidents** for analyst review. It does not detect a host being compromised, reconstruct lateral hops, or retrain the existing workstation's authentication model. Keeping the tasks separate lets the project use real customer incident labels without inventing path labels.

**Read the outputs:** [run report](../../results_final_delivery/guide_org_v1/report.md) · [five-model comparison](../../results_final_delivery/guide_org_v1/comparison.csv) · [paper table, LaTeX](../../results_final_delivery/guide_org_v1/guide_table.tex) · [pre-score protocol](protocol.md). This is a companion experiment, not a new version of the sealed Phase 3 submission or a live pilot.

The completed run scored 47,517 test observations before reading their grades. Of these, 45,393 had an eligible verdict across 614 held-out organizations. Logistic regression had the highest pooled AP (0.3196); the temporal graph scorer's AP was 0.2846 versus 0.2832 for history XGBoost. The paired 95% interval for that difference includes zero. [Open the two-page addendum](../../results_final_delivery/guide_org_v1/GUIDE-Triage-Addendum.pdf) or [edit its standalone LaTeX source](../../results_final_delivery/guide_org_v1/GUIDE-Triage-Addendum.tex).

## Rebuild on this computer

1. From the project root, open PowerShell. Use the existing project environment; it has the project's science packages and CUDA PyTorch. On a fresh machine, install Python 3.11 and uv, then run `uv sync --frozen --extra dev`; a CUDA-enabled PyTorch installation is required only for GPU acceleration. The same model code can run on CPU.
2. Run `.\Rebuild-GUIDE-Triage.cmd --out results_final_delivery\guide_rerun_01` to keep the original and make a fresh run. Output directories must be new or empty. If only the default GUIDE results directory is missing, `.\Rebuild-GUIDE-Triage.cmd` rebuilds it. The ordinary analyst/demo launcher does not train research models.
3. With the verified input cache present, the run is local and offline. If absent, the launcher uses the authenticated Kaggle client to stream the specified sample. If needed, sign in via `uv tool run --with six --from kaggle==2.2.5 kaggle auth login`. Do not put a token or a sign-in URL into scripts or a paper. Keep the input cache when demonstrating regeneration.
4. Training, selection and scoring all run from scratch; the fresh fit directory is recorded in `receipt.json` under `work_directory`. It includes model files and held-out score records. Neither raw evidence nor individual incident scores belong in the paper.

The launcher also writes the standalone LaTeX addendum and, with local pdfLaTeX, its PDF. To typeset just the addendum from an existing full experiment: `.\.venv\Scripts\python.exe -m research.guide_org_v1.addendum --out results_final_delivery\guide_org_v1`.

To recompute just the evaluation from the **same locked scores**, without training:

```powershell
$fit = (Get-Content results_final_delivery\guide_org_v1\receipt.json -Raw | ConvertFrom-Json).work_directory
.\.venv\Scripts\python.exe -m research.guide_org_v1.run --reevaluate "$fit" --out .build\guide-org-v1\audit-01
```

This writes the four evaluation CSVs and JSON to a fresh folder; it checks hashes of the input and scores. To exercise the independent fixtures: `.\.venv\Scripts\python.exe -m pytest -q research/guide_org_v1`.

## How the study works

**Verified on this PC (25 November 2026).** Two independent fits from the cached data took 105.4 s and 101.5 s, excluding download and typesetting. All five numerical model-fit digests matched. The prediction ledger was byte-identical (SHA-256 `be368fa03fe5553dc7f855523c86e1b417d824e94dbcfba0427febd2f38e108a`), as were all evaluation tables, the cohort, the Markdown report and both LaTeX sources. The PDF was regenerated and its two A4 pages visually checked in the published copy; PDF metadata can differ between builds. A separate evaluation-only run also recreated the four metric CSVs and evaluation JSON byte for byte. Verification: 31 GUIDE tests and 7 subtests passed; the existing repository suite reported 569 passed and 16 skipped.

| Stage | Choices that affect interpretation |
|---|---|
| Intake | First 1,000,000 evidence records in publisher order from version 2 of GUIDE_Train.csv. Ten fields retained; IDs stored as strings. The input receipt hashes the exact source prefix and the local Parquet copy. No rows selected using the outcome. This is a slice, not guaranteed complete incident history. |
| Split | Fixed hash of organization ID. Every incident from an organization belongs exclusively to training, validation or test. Organization and incident IDs are not features. Test organizations start with no history. This does not hold out a named attack family. |
| Observation | Use only the first observed alert of each incident at its earliest reported second. Category, detector, evidence entity types and counts are shared across arms. Later records can settle the analyst label, never the incident inputs. Ground-truth grades are isolated from all graph code. |
| Graph | A prior incident can send a message only via a qualifying shared device or account at the same organization, in the preceding 24 hours. Equal-second cases cannot see one another. No host-to-host communication or movement is inferred from such links. |
| Comparison | Logistic regression; current-only XGBoost; XGBoost with the same two history summaries as the graph; static neural ablation; and a learned temporal graph scorer. The neural arms have matched architecture, seed and stopping rule. The graph uses time-decayed message aggregation, not recurrent TGN memory. The matched tree is not a stacked XGBoost-on-TGNN model. |
| Evaluation | First predict every observed incident at test organizations. Save/hash scores before joining held-out incident grades. Unknown/conflicted cases are excluded from metrics. Primary metric: pooled AP. Secondary: AUROC, equal-site AP on mixed-class sites, and true incidents found when retrospectively reviewing up to five labeled candidates per organization per eight-hour shift. AP is not accuracy. |

## Output and provenance

- `comparison.csv`: all models on the same eligible incidents; includes workload counts and competitive-shift columns (more than five candidates).
- `per_org.csv`: results by publisher-anonymized organization. `lateral.csv`: first-alert lateral-category subgroup using the **same overall queue**. A positive incident grade does not verify the lateral alert itself.
- `uncertainty.csv`: paired organization-resampled intervals for three prespecified differences. `cohort.csv`: eligibility and graph-history coverage, by split.
- `receipt.json`: source/version/digest, code and protocol digests, input and prediction hashes, model configurations, software versions and actual compute device. `evaluation.json`: machine-readable results. `report.md` and `guide_table.tex`: readable and paper-ready outputs.
- Data: [Microsoft GUIDE, version 2](https://www.kaggle.com/datasets/Microsoft/microsoft-security-incident-prediction/versions/2). Cite [Freitas et al., AI-Driven Guided Response for Security Operation Centers](https://arxiv.org/abs/2407.09017). Relevant caveats: customer incident labels, perturbed timestamps and missing independent hop-level ground truth. The source measures historical analyst judgments; it does not guarantee an incident was identifiable in real time.

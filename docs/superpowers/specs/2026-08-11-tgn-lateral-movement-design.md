# TGNN Lateral-Movement Research Prototype Design

**Date:** 2026-08-11
**Project directory:** `C:\Users\nitro\OneDrive\Desktop\MajorProject`
**Status:** Historical design record. The implemented production matrix evaluates LANL event detection only. The proposed controlled-scenario adapter and its path/unseen-technique metrics were not implemented or executed and must not be cited as results.

## Objective

Build a completely local, reproducible research prototype that learns normal host-to-host authentication behaviour, assigns anomaly scores to new temporal edges, reconstructs suspicious ordered paths, compares temporal graph learning with traditional and static-graph baselines, and exposes saved runs through an interactive replay dashboard.

The project must regenerate its complete `results\` directory when that directory is deleted and the user runs `run_project.ps1`. Reported comparisons must be derived from the configured experiments; the implementation must not fabricate a TGNN advantage or use test labels to tune models, thresholds, features, or subsets.

## Scope

Version one uses the official LANL Comprehensive Multi-Source Cyber-Security Events authentication data and red-team labels. The download consists of `auth.txt.gz` and `redteam.txt.gz`; flow, DNS, process, and live-capture data are excluded. The full archives are retained locally, but experiments use a deterministic, documented chronological subset suitable for a laptop with 16 GB RAM and a 4 GB GPU.

LANL supports real event-level red-team evaluation but does not provide attack-family labels or complete attack-path ground truth. This historical design proposed a separate controlled scenario, but the production pipeline does not implement or run that adapter. Generated path sequences are exploratory and unvalidated; no controlled-scenario or unseen-technique result is claimed.

## Repository and Runtime

The repository has five main areas:

- `src\latmove_tgn\`: Python data, feature, model, path, evaluation, reporting, API, and orchestration modules.
- `dashboard\`: Next.js and TypeScript replay interface.
- `data\`: ignored raw archives, processed Parquet partitions, fixture data, and controlled scenarios.
- `artifacts\runs\`: ignored checkpoints and immutable per-run prediction artifacts.
- `results\`: regenerable paper tables, figures, summaries, and provenance records.

The Python application runs in a project-local environment with a supported Python version. Node dependencies remain local to `dashboard\`. Root-level PowerShell entry points install/check prerequisites, download data, run the research pipeline, start the application, and verify the project.

## Data Acquisition and Subset Protocol

`scripts\download_lanl.py` requests an official LANL download token using the supplied email and the declared academic-research purpose. Downloads are resumable, written first to a partial filename, and atomically renamed only after completion. Before downloading, the script validates available disk space. Raw archives are excluded from Git and results packages.

The preprocessor streams the gzip archive rather than expanding it in place or loading it into memory. It validates the documented nine-column authentication schema, exact four-field red-team keys, monotonic timestamps after sorting/partitioning, and one-to-one label matches. The delivered implementation records official cross-file reconciliation and evaluates only keys with exactly one authentication match; absent keys and keys matching multiple indistinguishable rows are excluded and counted. Structural corruption, inconsistent reconciliation, or leakage causes the pipeline to stop.

Subset selection is deterministic and recorded in `data\processed\lanl\subset_manifest.json`. It uses chronological benign context for training and validation plus a fixed test horizon. Labels retain all unambiguous matched red-team events but do not select surrounding benign rows; ambiguous candidate rows are excluded from feature state. Labels may not affect fitted preprocessing, model weights, hyperparameters, or thresholds. The manifest records archive fingerprints, time ranges, row counts, class counts, reconciliation, selection rules, and excluded rows.

Events use half-open `[start, end)` windows. Equal timestamps stay together and are scored atomically. Training, validation, and test data are separated only by time.

## Features and Model Contract

Features are calculated only from events strictly earlier than the event or equal-timestamp batch being scored. They include pair frequency, source and destination recency, recent source fan-out, recent destination fan-in, authentication type, logon type, success/failure history, self-loop status, and time gaps. Vocabularies, scalers, and encoders are fitted on training data only.

Every model implements the same interface:

1. `score_before_observe(batch)` returns one finite anomaly score per event.
2. `observe(batch)` updates online temporal state after the complete equal-timestamp batch has been scored.
3. `reset_state()` clears replay state.
4. Checkpoint save/load reproduces the next-event score within a declared tolerance.

Models in the comparison matrix are pair rarity, Isolation Forest, GRU link prediction, static GraphSAGE link prediction, and a Temporal Graph Network. The TGN combines encoded authentication features, node memory, time encoding, recent-neighbour graph context, and a link decoder trained through self-supervised positive/negative link prediction. Negative destinations must already be visible at the event time and must not equal the true destination.

## Suspicious-Path Reconstruction

The path builder receives thresholded `source -> destination` alert edges. It extends a candidate only when the next source equals the previous destination, timestamps strictly increase, the time gap is within the configured limit, no node repeats, and the hop count remains between two and five. Bounded beam search controls runtime. Duplicate prefixes are removed when an equivalent maximal path exists.

Edge-score aggregation compares maximum, arithmetic mean, and geometric mean. Explanations mention only calculated evidence such as a new host pair, elevated fan-out, unusual destination, failure-rate change, or short inter-hop delay. Attention weights are not presented as explanations.

## Experiment and Evaluation Protocol

Experiments run with seeds 42, 43, and 44. Preprocessing and model fitting receive training events only. Hyperparameter and alert-threshold selection receive validation predictions only. Test labels enter metric functions only after chronological inference has finished. Learned weights remain frozen during test replay.

The implemented comparison reports precision, recall, F1, PR-AUC, false alerts per million label-0 test events, detection delay, training time, inference throughput, and peak memory. The controlled-scenario metrics listed in the original design were not produced. Accuracy is secondary and is never the lead metric.

TGN ablations disable time encoding, node memory, edge/message features, and path aggregation one at a time without changing dataset partitions or test events. Each result contains per-seed values, mean, sample standard deviation, and confidence intervals where the sample size supports them. Comparisons highlight statistically supported advantages and preserve unfavourable or inconclusive results.

## Reproducible Results Contract

Running `run_project.ps1` performs environment checks, ensures raw data exists, preprocesses when required, trains/evaluates the configured matrix, aggregates metrics, renders figures, validates outputs, and exits non-zero if any required artifact is missing or inconsistent. If only `results\` is deleted, the command recreates it from raw/processed data and cached or newly trained run artifacts according to an explicit `-ReuseArtifacts` option. The default paper command recomputes experiments rather than copying bundled tables.

`results\` contains:

- `README.md` describing how every result was produced;
- `manifest.json` with dataset fingerprints, Git revision, commands, configurations, seeds, and software/hardware versions;
- `dataset_statistics.csv` and split/label audit reports;
- `per_seed\` machine-readable metrics for every model and ablation;
- `tables\` CSV, Markdown, and LaTeX comparison tables;
- `figures\` PNG and PDF PR curves, model comparisons, ablations, delays, runtimes, and memory plots;
- `summary.json` and `summary.md` with automatically generated factual findings;
- `limitations.md` distinguishing LANL, controlled-scenario, and unsupported claims.

Generation uses temporary output followed by atomic replacement so a failed run cannot leave a seemingly complete `results\` directory.

## Local Application

FastAPI reads saved artifacts without importing training code or mutating runs. It exposes health, run-list, summary, event-window, and suspicious-path endpoints. Replay windows follow `[from, to)` semantics, scores and thresholds use one consistent scale, and timestamps are represented consistently from LANL-relative seconds.

The dashboard provides run and model selection, metric cards, a comparison table, precision-recall and ablation charts, an event timeline, replay controls, a Cytoscape topology, path highlighting, filters, and evidence panels. Empty and incomplete runs have explicit states. The application does not claim to inspect live traffic.

## Failure Handling

The download layer handles network interruption through resumable partial files and clear retry instructions. Configuration errors, insufficient disk, malformed schemas, inconsistent label reconciliation, split overlap, out-of-order batches, non-finite scores, changed test weights, disconnected paths, and incomplete result packages fail with actionable messages. Unmatched and ambiguous published label keys are excluded and reported under the fixed reconciliation policy. Optional GPU acceleration may fall back to CPU; the selected device and runtime are recorded.

## Testing and Completion Criteria

Implementation follows test-first development. Unit tests cover parsing, exact labelling, temporal splitting, past-only features, equal-timestamp atomicity, negative sampling, metric arithmetic, model contracts, TGN memory order, and path rules. Integration tests cover preprocessing audits, checkpoint replay, threshold isolation, test-label isolation, experiment artifacts, FastAPI contracts, result regeneration, and the synthetic end-to-end pipeline. Frontend tests cover contract validation, time/score formatting, filters, selection, replay, paths, and empty states.

Completion requires fresh evidence that:

1. all Python and frontend tests pass;
2. linting and type/build checks pass;
3. a clean fixture run travels from raw input through API and dashboard;
4. deleting `results\` and running the documented command recreates a validated result package;
5. the LANL research-subset matrix completes for all required models and seeds, or any infeasible comparison is explicitly marked with evidence rather than silently omitted;
6. the detailed root README allows a new user to install, reproduce results, start the dashboard, interpret tables, cite the data, and understand limitations.

## Ethical and Research Claims

Only public, de-identified LANL data is used by the production experiment matrix. The project detects suspicious temporal behaviour; it does not guarantee zero-day detection. It does not claim that LANL supplies complete paths or multiple attack families. A TGNN advantage is reported only where generated evidence supports it, while negative and inconclusive comparisons remain visible.

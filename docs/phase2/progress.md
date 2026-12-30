# Phase 2 execution ledger

> **Active execution policy — 15 November 2026:** hosted Kaggle and Colab only.
> Use [the revised plan](../../phase2_online_only_plan_2026-11-15.md) and
> [runtime amendment](runtime-amendment-2026-11-15.md). AWS launch instructions
> and account-recovery dependencies below are historical. Local model/research
> compute is not authorized by the latest instruction.

## Current continuation — 2026-11-24

- **Latest check (13:16 UTC):** core seed-43 slice 03
  `supsen/latmove-flow-core-s43-slice03-20261124/1`, core seed-44 slice 02
  `supsen/latmove-flow-core-s44-slice02-20261124/1` are **RUNNING**. Read-only
  seed-43 audit `supsen/latmove-flow-report-s43-slice02-20261124/1` is **COMPLETE**.
  Both training
  tasks retain independent state, 180-minute bounds and 11,100-second provider
  limits; the audit has a 30-minute envelope / 2,700-second provider limit.
- Seed-43 slice 02 returned **124** and preserved snapshot `02f767af…`; all **321
  members** verified on download. Five core completion markers are present:
  attention-TGN, GRU, exact mean, learned hybrid and no-risk. The no-path head
  started; all five available runs now passed the fresh online report audit.
  Evidence: `evidence/notebook-20261115/core-s43-slice02/`.
- Seed-44 slice 01 returned **75** and preserved snapshot `4ef74785…`; all **311
  members** verified on download. Online audit passed attention-TGN: AP
  **0.001231759327**, recall **0.00**, FP **2,535**, FP/M negative-labeled **10,140**.
  GRU reached epoch 6 in the saved log. Evidence:
  `evidence/notebook-20261115/core-s44-slice01/`. Unique coverage after the new
  seed-43 audit is **17/55 focused, 13/35 core**.
- Seed-43 private Dataset `/3` and seed-44 private Dataset `/1` are **READY**.
  Their manifests and both uniquely named pointers passed remote byte readback;
  archive names/sizes match. Dataset receipts:
  `evidence/notebook-20261115/core-s43-dataset-v3.json` and `core-s44-dataset-v1.json`.
- Fresh seed-43 report **passed**: twelve core outputs (seven seed-42 and five
  seed-43), all **36 operating-point rows**, all seven report files hash-verified.
  Evidence: `evidence/notebook-20261115/flow-report-s43-slice02/`. Hybrid AP
  **0.000861552154**, mean AP **0.002557638769**; difference **-0.001696086615**,
  reversing the seed-42 positive difference. Hybrid recall is **0.04** with
  **12,229 false alerts** at the validation-selected primary rule. Five-seed
  uncertainty remains pending. Repeated suites: 59 phase-2 tests (14.07 s) and
  13 archived-source regressions (1.15 s).

### Earlier seed-42 publication and training slices

- Revised manuscript sources include the complete eleven-method seed-42 audit,
  base-TGN selection/result and all 33 budget rows. Packaging now includes merge
  provenance only when the source report declares it. Hosted helper check
  `supsen/latmove-paper-checks-20261124/1` **COMPLETE / passed**: **5 integrity tests**
  (0.06 s), fatal lint and source/generated-notebook syntax passed; all ten
  declared check files verified on download. Evidence:
  `evidence/notebook-20261115/paper-checks/`.
  PDF build `supsen/latmove-paper-20261124/1` **COMPLETE / passed** from
  `artifacts/portable/paper-notebook-v5/`, source archive SHA-256
  `8de702c9ebcc83151a11eae62c6d87e6efe816971108bd90d9610ae0e6f9c25c`.
  All **40 build artifacts** passed download hashes; all **five pages** passed
  visual review. Updated `paper/phase2/main.pdf` SHA-256:
  `6e1724e3528401c0e519ea6c73e9b696fcd6f9cb54c2d87336e78ec8e2b7c9e6`.
  Evidence: `evidence/notebook-20261115/paper-seed42-complete/`. Previous PDF and
  receipt preserved in `paper/phase2/releases/previous-90a3e9fccfa6/`.
- **Seed-42 complete:** controls slice 03 returned **0**, verified **4/4 controls**
  and preserved all eleven seed-42 completion markers. Snapshot `c0960f36…` and
  all **306 members** passed transfer checks. Together with the seven audited
  core methods, all eleven seed-42 methods have verified final outputs. Evidence:
  `evidence/notebook-20261115/controls-s42-slice03/`. Repeated **59 phase-2 tests**
  (13.07 s) and **13 archived-source regressions** (1.02 s).
- **Fresh base-TGN report passed:** `supsen/latmove-flow-report-controls-slice02-20261124/1`
  verified ten available primary-lineage methods and 30 operating-point rows;
  all seven report files passed transfer hashes. Base-TGN AP **0.001870619126**,
  recall **0.00**, FP **776**, FP/M negative-labeled **3,104**. Its verification
  snapshot `f28ce0e0…` and all **298 members** passed byte checks. Evidence:
  `evidence/notebook-20261115/flow-report-controls-slice02/` and
  `controls-s42-slice02-audit/`. Unique coverage is now **12/55 focused, 8/35 core**.
- Seed-43 continuation version 1 failed before research because its remote core
  pointer contained the controls snapshot reference. Names/sizes alone had not
  caught that transport mismatch. Dataset `/2` uses unique pointer filenames and
  serialized upload; remote manifest and both pointer hashes **passed readback**.
  Notebook `supsen/latmove-flow-core-s43-slice02-20261124/2` is **RUNNING**. Failure
  and recovery: `evidence/notebook-20261115/core-s43-pointer-recovery.json`.
- Seed-44 core `supsen/latmove-flow-core-s44-20261124/1` is **RUNNING** in the slot
  freed by controls. It pins Dataset `/4` and the three frozen seed-42 selections.
  Seed 43 uses its repaired private Dataset `/2`; both have independent state,
  180-minute controller bounds and 11,100-second provider limits. At most two
  training tasks remain active.
- Complete seed-42 state is preserved in private Dataset `/5`, **READY**, package
  `artifacts/portable/flow-branches-v7/`. Manifest and both uniquely named pointers
  passed remote byte readback. All-eleven read-only report
  `supsen/latmove-flow-report-seed42-complete-20261124/1` **COMPLETE / passed**:
  all **11 methods**, **33 operating-point rows** and **seven declared report files**
  verified. Repeated **59 phase-2 tests** (14.32 s) and **13 archived-source
  regressions** (1.08 s). Current report:
  `evidence/notebook-20261115/flow-report-seed42-complete/`.
- Seeds 45 and 46 are **prepared, not submitted**, in
  `artifacts/portable/flow-core-s45-v1/` and `artifacts/portable/flow-core-s46-v1/`,
  pinned to the complete seed-42 branch `/5` and the three frozen selections.
  Submit as slots open after collecting/resuming the active seed-43/44 tasks.
  Five-seed uncertainty remains pending; the seed-42 paper update is published.

### Recovery and initial resubmission — earlier on 24 November

- **Initial continuation (08:14 UTC):** controls slice 03
  `supsen/latmove-flow-controls-s42-slice03-20261124/1` and core seed-43 slice 02
  `supsen/latmove-flow-core-s43-slice02-20261124/1` were **RUNNING** at that check. Both resumed
  byte-verified snapshots with independent writable state, 180-minute controller
  bounds and 11,100-second provider limits. Read-only report
  `supsen/latmove-flow-report-controls-slice02-20261124/1` is **RUNNING** with a
  30-minute controller gate and 2,700-second provider limit.
- Controls slice 02 is provider **COMPLETE / research INTERRUPTED (124)**.
  Snapshot `1701ba5b…` and all **279 members** passed transfer checks. All **4/4
  base-TGN grid trials** finished; validation selected hidden dimension 64 /
  learning rate 0.003. Base-TGN, supervised XGBoost and rarity completion markers
  are present; Isolation Forest is still missing in this lineage. A fresh hosted
  audit is pending because its embedded start-of-stage audit remains stale.
  Evidence: `evidence/notebook-20261115/controls-s42-slice02/`.
- Core seed-43 slice 01 is provider **COMPLETE / research INTERRUPTED (75)**.
  Snapshot `35337db3…` and all **260 members** passed transfer checks. The online
  stage audit verified **1/7 requested runs**: attention-TGN AP **0.000366422457**,
  recall **0.00**, **14,616** false alerts (**58,464/M negative-labeled**) at the
  validation-selected 1,000/M threshold. GRU reached epoch 6 in the saved log;
  its checkpoint is retained. The three frozen seed-42 selection hashes are
  unchanged. Evidence: `evidence/notebook-20261115/core-s43-slice01/`.
  Unique coverage across the prior combined audit and this stage audit is
  **11/55 focused runs, 8/35 core runs**; the new base-TGN marker is not yet counted.
- Private controls branch Dataset `/4` is **READY** from
  `artifacts/portable/flow-branches-v6/`, manifest SHA-256
  `5e508ea4dc79f86073dce866ce81daad020b53035cb1a7ee0ec8826c737a817a`.
  Private seed-43 Dataset `supsen/latmove-flow-core-s43-snapshots-20261124/1` is
  **READY** from `artifacts/portable/flow-core-s43-branches-v1/`, manifest SHA-256
  `432787c223bd6e58002b37d0e8371a73889ed09926b4df4f461653e8df9ce9a8`.
  Both remote five-file inventories and archive sizes match their packages;
  hosted consumers enforce the pinned manifests, snapshots and identities.
- Seed-44 core was initially **prepared, not submitted** in `artifacts/portable/flow-core-s44-v1/`,
  pinned to the verified controls branch `/4` and the three frozen seed-42
  selections. Submit when a training slot opens, keeping at most two active.

### Earlier work on 24 November

- Authenticated Kaggle `kernels list --mine --page-size 1` succeeded for **supsen**
  on **24 November 2026**.
- **Slice 03 retrieved successfully:** research return code 0; online audit passed
  **7/7 seed-42 core outputs**. Snapshot `189567cb…` and all 206 members passed
  transfer checks. Repeated 59 phase-2 tests (10.98 s) and 13 archived-source
  regressions (2.14 s) before work. The session completed in about 101 minutes.
- New ablations: no-risk AP **0.023300**, recall **0.32**, FP **327**; no-path AP
  **0.022923**, recall **0.32**, FP **335**; no-sequence AP **0.016255**, recall
  **0.26**, FP **566**. Frozen expert/head selection hashes are unchanged.
- Branch Dataset version 2 is **ready**, uploaded from
  `artifacts/portable/flow-branches-v4/`. Manifest SHA-256
  `a96fef4f656f29ca848d6dbb223735f256f6ff431b0bf44a7bdcb27b648f8f21`.
- Combined audit `supsen/latmove-flow-merge-core7-20261121/1` **COMPLETE / passed**:
  **10/55 focused runs, 7/35 core runs**, all 30 operating-point rows regenerated.
  Event alignment, metric/threshold regeneration, expert fingerprints and exact
  mean arithmetic passed. Repeated 59 phase-2 tests (11.95 s), 13 archived-source
  regressions (1.05 s) and four branch-integrity tests (0.11 s). Final snapshot
  `6dd8d245…` and all **262 members** verified on download; all eight report files
  verified. Evidence: `evidence/notebook-20261115/merged-core7-s42/` and
  `flow-report-core7-s42/`.
- Original controls `supsen/latmove-flow-controls-s42-20261121/1`: provider
  **COMPLETE**, research **INTERRUPTED (return 75)**. Archived four-control stage,
  seed 42, 180-minute bound and 11,100-second provider limit. Downloaded snapshot
  `8276c5e3448ad38dd76340446fba90b6a62b60bb9ab732d948e35aa018a70543`
  and all **228 members** verified. First **2/4 base-TGN grid trials** completed;
  the third reached **epoch 6 per the saved log**. **No final controls outputs**.
  Frozen attention-TGN/GRU/hybrid selection hashes are unchanged; coverage stays
  **10/55 focused, 7/35 core, 30 operating points**. Receipts:
  `evidence/notebook-20261115/controls-s42-slice01/`.
- Private branch Dataset `/3` from `artifacts/portable/flow-branches-v5/` is
  **READY** after completing the interrupted upload. Manifest SHA-256
  `681af2101cb279170b9f610166034c064003f0fecbc2d53565fa3b7baccda30f`.
- Controls slice 02 `supsen/latmove-flow-controls-s42-slice02-20261124/1` and
  seed-43 core `supsen/latmove-flow-core-s43-20261124/1` were submitted, each with
  an isolated runtime/cache, 180-minute controller bound and 11,100-second
  provider limit. Independent model/seed parallelism follows the active plan;
  at most two training tasks are active. Their saved outputs were subsequently
  retrieved and resumed as recorded above.
- Refreshed controls merge/report `supsen/latmove-flow-merge-controls-20261124/1`
  **COMPLETE / passed**: **10/55 focused runs, 7/35 core runs**, all 30
  operating-point rows preserved. Repeated 59 phase-2 tests (14.50 s), 13
  archived-source regressions (1.33 s) and four branch-integrity tests (0.11 s).
  Snapshot `01bd42b3ea13f53e15a6c8abe9ff949bae8d462adbe31a58a1bea3508e7cd3fd`
  and all **284 members** passed hash/size/inventory/identity verification;
  all eight report files passed download hashes. Evidence:
  `evidence/notebook-20261115/merged-controls-s42/` and
  `evidence/notebook-20261115/flow-report-controls-slice01/`. Use the latter's
  `result-audit.json` for the current ten-run coverage; the snapshot's top-level
  `evidence/result-audit.json` remains the earlier seven-core-run stage audit.
  The base-TGN final control and seed-43 outputs remain pending in the current
  report inventory.
- Subagents updated the verified handoff and added explicit selection pins for
  later core seeds. `supsen/latmove-selection-checks-20261124/1` **COMPLETE / passed**:
  **38 standalone integrity tests** (0.19 s), fatal lint and generator/notebook
  syntax passed. All ten declared check artifacts verified on download. Evidence:
  `evidence/notebook-20261115/frozen-selection-checks/`. These are helper-integrity
  checks, separately identified from the archived trainer's regression suites.
- Manuscript source includes all ten methods and the completed seed-42 ablations.
  Hosted build `supsen/latmove-paper-20261121/2` **COMPLETE / passed**: **five pages**,
  all **41 declared build artifacts** verified; source/evidence checks, hosted
  compilation, text gates, rendering and five-page visual review passed.
  Current `paper/phase2/main.pdf` SHA-256:
  `90a3e9fccfa621bf6bf264339d5287948dd82c2ea023a186bac7c08c640d85aa`.
  Receipts/previews: `evidence/notebook-20261115/paper-core7-s42/`; preceding PDF
  preserved in `paper/phase2/releases/previous-b7377ccf2bdd/`.

### Earlier continuation and verified release

- Downloaded and byte-verified static snapshot `6b31d56c…` (160 members) and core
  slice-02 snapshot `59be7da4…` (158 members). Static work returned 0; core work
  returned 124 despite the provider's COMPLETE status. The snapshot includes
  hybrid selection and mean/hybrid outputs beyond its stale two-run audit.
- Created private Dataset `supsen/latmove-flow-branches-20261121/1`, confirmed
  **ready**, with flat explicit pointers and intact opaque snapshot archives.
  Manifest SHA-256 `d231a411090257dfa4a14f22821654e2697008aafd2c32026d7803875f8b1f16`.
  The failed older merge had no notebook outputs mounted; the replacement uses
  the Dataset and hard-coded content identities.
- `supsen/latmove-portable-branch-integrity-checks/1` **COMPLETE**: four integrity
  tests passed online, generated-notebook/source syntax and fatal lint passed.
  Download verified all 18 declared files; receipts in
  `evidence/notebook-20261115/branch-checks/`.
- `supsen/latmove-flow-merge-s42-20261121/1` **COMPLETE / passed**: 7/55 focused
  runs and 4/35 core runs verified; all 21 registered operating-point rows and a
  generated LaTeX table preserved. Same-expert fingerprints, exact float32 mean,
  event alignment and regenerated metrics/thresholds passed. Repeated gates:
  59 phase-2 tests (13.82 s), 13 archived-source regressions (1.20 s), four merge
  tests (0.11 s). Merged snapshot `af945563…` and all 214 members verified.
  Report: `evidence/notebook-20261115/flow-report-merged-s42/`.
- Learned hybrid AP **0.023353**, recall **0.32**, FP **328**, FP/M negative-labeled
  **1312**; exact mean AP **0.022882**, recall **0.28**, FP **268**, FP/M **1072**.
  AP difference **+0.000471623714** is descriptive; higher recall has more false
  alerts. Supervised XGBoost AP **0.631668**, recall **0.74**, FP **115** stays in
  its distinct supervised interpretation. Five-seed uncertainty remains pending.
- `supsen/latmove-flow-core-s42-slice03-20261121/1` was submitted with the original archived
  trainer, latest pinned core state, seed 42, 180-minute bound and 11,100-second
  provider limit. All three hybrid ablations subsequently completed as recorded
  above; baseline TGN remains the next control task.
- The earlier manuscript release included the verified comparison and limitations.
  Hosted build `supsen/latmove-paper-20261121/1` **COMPLETE / passed**: five pages,
  source/evidence checks, three XeLaTeX passes plus BibTeX, PDF text gates and
  online rendering passed; all five pages visually inspected. All 41 declared
  build artifacts verified on download. That release's PDF SHA-256
  `b7377ccf2bdd30c20413ee7ce4962a26fa634523f8014f8a2379dd38013b6eb7`.
  It is now preserved in `paper/phase2/releases/previous-b7377ccf2bdd/`; its own
  previous release remains in `paper/phase2/releases/previous-808da06c9126/`;
  receipts/previews in `evidence/notebook-20261115/paper-flow-s42/`.

## Earlier notebook continuation — 2026-11-15

**Research continuation submitted:** `supsen/latmove-flow-core-s42-20261115/1`,
CPU, seed 42, core seven methods, 90-minute envelope and 5,700-second provider
timeout. Resume source is verified recovery notebook version 1 and snapshot
`8244585fd3fd04ec09186ad15167c7062aef42e6a4e442887df5bd550bf7aa56`.
No final flow-result completion is asserted until its output audit is retrieved.

**Slice 01 inspected and resumed:** reached the bounded cutoff (return 124),
exported snapshot `622dc0dc0b6c76305a3e8d5a945404f775fa6c2bd250f29ae6063a4130418f90`
with 111 hash-verified members. Read-only report `supsen/latmove-flow-report-20261115/1`
passed and audited **2/7 seed-42 outputs**: attention-TGN AP 0.016255, recall 0.26,
FP 566; GRU AP 0.011733, recall 0.12, FP 284. The six three-budget rows are preserved.
Hybrid head grid progress is saved; no hybrid/mean result is yet verified.
`supsen/latmove-flow-core-s42-slice02-20261115/1` is running from the exact slice-01
snapshot, with a measured-resource extension to 180 minutes (15-minute export
reserve, provider limit 11,100 seconds). No research trainer/source changes.

In parallel, submitted `supsen/latmove-stream-probe-20261115/1`: independent
generated-load engineering probe, 300 seconds at 10 events/second, trained saved
bundle, internal HTTP/SSE, duplicate handling and journal restart. Provider
limit 45 minutes; measurement subprocess limit ten minutes. All research/model
execution remains on Kaggle. A separately hashed online reporting program is
being prepared to audit flow outputs and regenerate the three registered alert
budgets once preserved predictions are available.

**Streaming pilot passed online:** all 3,000 generated events scored at 10/s;
2,000 post-warm-up events measured; p95 scoring 1.1046 ms, p95 receive-to-SSE
2,620.8001 ms, zero final backlog and exact restart score parity (absolute error
0.0). All nine gates passed, with no stream errors. Eight artifact hashes passed
download verification; receipts are in `evidence/notebook-20261115/stream-probe/`.
The full 30-minute target remains separate: now submitted as
`supsen/latmove-stream-30min-20261115/1` with 1,800 seconds at 10/s, a 35-minute
measurement process-group limit and a 60-minute provider limit.

**Full 30-minute target passed:** 18,000 generated events at 10/s, 17,000
post-warm-up measurements, p95 scoring 1.2775 ms, p95 SSE delivery 2,991.0836 ms,
maximum delivery 5,991.622 ms; all nine gates passed, zero final backlog and exact
restart score parity. Receipt/artifact hashes verified and copied to
`evidence/notebook-20261115/stream-30min/`. Viewer version 3 completed against
this preserved output and generated a hashed HTML evidence view. It is labeled
saved generated-load replay, not a live collector or detection-efficacy result.

Manuscript source `paper/phase2/notebook-results.tex` now includes portable
recovery, distinct notebook measurements and the two audited flow expert rows.
Hosted build `supsen/latmove-paper-20261115/2` is running. The first build compiled
but its PDF text gate used case-sensitive title matching; the corrected gate
checks the actual uppercase IEEE section title without weakening metric checks.

**Notebook manuscript release passed:** version 2 compiled to four pages, passed
PDF text checks and online previews, all pages visually inspected. Thirty-six
build-artifact hashes verified. Current `paper/phase2/main.pdf` SHA-256 is
`808da06c9126d653c0939a4c302e4d5603e8921aa906b256be584ede17a906bd`;
the preceding three-page PDF is preserved in
`paper/phase2/releases/previous-008b4bdf5520/`. Detailed build receipts are in
`evidence/notebook-20261115/paper/`.

Static flow control task `supsen/latmove-flow-static-s42-20261115/1` submitted
from the first core snapshot: rarity, Isolation Forest and supervised XGBoost
without waiting for base-TGN selection. No mutable filesystem/cache is shared
between notebooks; scientific source/data remain unchanged. Computation limit
15 minutes, followed by a verified snapshot export; provider limit 45 minutes.

See [online-only handoff](online-only-handoff.md) for the active commands, limits,
input hashes, notebook versions and verification receipts. Authenticated Kaggle
CLI access succeeded for `supsen`; private input Dataset version 3 is ready and
CPU verification notebook version 3 is **COMPLETE**. The saved cache is preserved
in `artifacts/portable/flow-20261115-v3/`; all 36 package members passed byte
readback locally and online. No scientific execution ran on the laptop.

Portable implementation adds managed Python 3.12.3, pinned CPU dependencies,
archived-source regression gates, signature/optimizer/selection audits,
missing-expert reconstruction, immutable hash-verified snapshots with two retained
generations, and an outer 90-minute default bound (15 minutes reserved for export).
Kaggle passed **59 phase-2 tests and 13 archived-source regressions**, all ten
original optimizer/signature/fingerprint checks, both frozen expert selections,
and the reconstructed serving-bundle load. Nine optimizer checkpoints are complete;
the second base-TGN checkpoint remains interrupted. The notebook took about eight
minutes; this does not estimate the research matrix's training time.

First online attempt exposed Kaggle's recursive ZIP extraction and Python 3.13
host image. Version 2 uses opaque `.bin` ZIP archives and bootstraps the required
Python version. Version 2 exposed a GRU-specific auditor/test fingerprint call;
version 3 corrected it using the shared network fingerprint. Failed receipts are
preserved. Existing scientific protocol bytes and historical evidence retain
their own identities.

Downloaded final snapshot `13225dc52a3c1e5046c4ba7febc7c3bf96d3c3a68a9f7ce5a287acfbd9bd0018`
and all 48 archive members passed byte transfer checks. Small, hashed online
receipts are under `evidence/notebook-20261115/verification/`. A separate fresh
Kaggle runtime **passed saved-output restoration**, repeated the 59/13 test suites
and real-checkpoint audit, and published snapshot
`8244585fd3fd04ec09186ad15167c7062aef42e6a4e442887df5bd550bf7aa56`.
All 67 members passed transfer hashes; receipts are in
`evidence/notebook-20261115/recovery/`. The seed-42
seven-method core task was submitted at that point; later verified counts and
continuations are recorded above. Colab/Drive runtime checks remain pending.

## Day 1 — 2026-11-11

Execution started. No subagents. New implementation is written in scoped batches.
Baseline checkout contains extensive user changes; no reset/clean/commit performed.

### Refreshed AWS evidence

Read-only AWS CLI checks succeeded with the existing account credentials:

| Check | Observed result |
|---|---|
| EC2 pending/running/stopping/stopped, us-east-1 | none |
| Free Tier plan | PAID / ACTIVE; USD 114.75 credits |
| S3 results `*/complete.json` | 648 markers |
| `006-train-auth/status.json` | interrupted, return code -15 |
| `007-train-flow/status.json` | absent (404) |
| `008-analysis/analysis_manifest.json` | 646 runs, 112 pairs, 9 incomplete |
| Cost Explorer September usage | USD 50.7012244174 |
| Cost Explorer October usage | USD 22.7936004850 |
| Cost Explorer November through queried November 12 boundary | USD 6.4276350010, estimated |
| Total account usage before credits | USD 79.9224599034 |

If all usage is project spending, remaining ceiling is **USD 20.0775400966**
before billing lag/storage. Credits are not a new project allowance. Account-wide
cost attribution is still unresolved; preserve the reserve while establishing it.
S3 timestamps explain the two-run marker/snapshot difference. Analysis was last
written at **2026-11-07 01:36:36 UTC**; authentication `star_tgn_hybrid-s46`
completed at **01:39:50 UTC** and `star_tgn_hybrid_no_risk-s46` at **01:52:17 UTC**.
A complete marker is not independently verified scientific provenance.

### Audit findings

- Legacy runner uses a shared cache without source identity; its trainer signature
  lists `use_time`, while base TGN uses `use_time_encoding`.
- Base TGN already implements all three mechanisms and serializes flags; the
  legacy runner does not expose canonical variant names.
- Prepared v3 manifests contain scaling statistics after runner loading, but omit
  categorical vocabularies. Export exact training vocabulary on the cloud; guessing
  category IDs would invalidate serving parity.
- No v3 checkpoint is present in the local mirror inspected at startup.
- Docker CLI is installed; Docker Desktop Linux daemon is unavailable. No accessible
  Wazuh manager or real multi-host collection has yet been established.

### Work log

Initial implementation batches completed:

- `cloud/phase2/`: canonical base/three-ablation runner, content-based source/cache
  identities, bounded-deadline requirement, resume receipts and completed-artifact
  hash verification, public/S3 inventory, cloud bundle export, frozen checkpoint check.
- `docs/phase2/expected-runs.json`: 770 expected (750 historical + 20 canonical),
  648 S3 completion markers, 122 pending. 340 locally mirrored runs passed public
  manifest/prediction hash checks; remaining markers require artifact retrieval.
  All rows remain ineligible for final paper selection until provenance audit.
- `src/latmove_tgn/streaming/`: strict frozen TGN bundle, fresh host state,
  weights-free snapshots, single-owner journal, deterministic timestamp groups,
  deduplication, late quarantine, capacity rejection and atomic outbox commits.
- `src/latmove_tgn/api/live_*.py`: writer/reader credentials, environment isolation,
  canonical JSON input/output and persistent SSE with cursor recovery.
- `src/latmove_tgn/connectors/`: Wazuh SSH/4624/4625 mapping, durable offsets,
  retries, native/fallback IDs, rename rotation and explicit rejection journal.
- `dashboard/app/live/`: actual identity, event feed/graph, context trails, raw-log
  text, operational counters and read-only stream reconnects.
- Lab/deployment runbooks and model-neutral paper outline started.

This is an initial implementation milestone, not completion of the four-week plan.

### Week 1 dependencies

1. Attribute prior AWS spending and recurring storage; measure a bounded work unit.
2. Inspect interrupted checkpoints and archived v7 source before historical resume.
3. Audit official reference training/checkpoint fingerprints, not just manifests.
4. Export a trusted checkpoint with exact vocabulary/scaling and validation threshold.
5. Establish three-host lab and Wazuh availability; register development sessions.
6. Pick venue/template; freeze serving candidate before held-out collection.

### Real checkpoint engineering receipt

Downloaded the existing trained AuthChain `background-20261106-DCOM/tgn-s42`
checkpoint into `.build/phase2-evidence/tgn-s42-model.pt` and verified it against
the original completion marker. SHA-256:
`42c5bc4cca174146189ae77bf0f7a2131840c8b216ad26e0fc5c573d9ddbae65`.
Two fresh-state loads produced exactly equal scores/state on four artificial
fixed feature vectors; parameter fingerprints were unchanged. Individual score
calls measured approximately 4.37 / 0.90 / 0.77 / 1.12 ms on this Windows machine.
These four calls are a serialization/inference check, **not** a serving-load or
detection-quality benchmark. Receipt: `.build/phase2-evidence/checkpoint-parity.json`.
Exact vocabulary export and trained-bundle operational feature parity remain pending cloud work.

### Browser verification

Production `npm run build` passed and includes `/live`. The Chrome Playwright
test passed through a real Wazuh-format fixture file → forwarder → authenticated
HTTP → frozen neural scorer → SQLite outbox → SSE → browser. It also verified
scoring before browsers connect, two read-only tabs, duplicate delivery,
reconnection and escaping log text. The backend used explicitly **untrained fixed
weights** in `demonstration` mode; this does not establish real Wazuh product
integration, operational transfer or detection effectiveness.

Command: `npx playwright test --config playwright.live.config.ts` from `dashboard`.
The separate config starts temporary local test servers and uses the production
dashboard build. Earlier Windows command-path quoting was corrected before the
successful run. SSE parsing unit test passed; TypeScript checking passed.

No new EC2 instance or paid model API session was started. Read/list/download
requests can incur ordinary AWS request/transfer charges; the billing view remains
estimated and needs refreshing before a paid compute session.

### Final checks for the initial implementation

| Check | Result |
|---|---|
| `python -m pytest tests/phase2 -q` | 19 passed; existing Starlette/httpx deprecation warning |
| Scoped Ruff over new Python implementation/tests | all checks passed |
| `npm test -- --run lib/__tests__/live.test.ts` | 1 passed |
| `npm run typecheck` | passed |
| `npm run build` | passed, `/live` generated |
| Chrome live fixture end-to-end test | 1 passed |
| Real trained checkpoint fixed-vector parity | exact; weights unchanged |

Crash injection covers after scoring, after observing, before SQLite commit and
after commit. Additional tests cover strict-past evidence, equal-time arrival
permutations, late records, source-aware ablation identities, checkpoint flag
round-trips, artifact tampering, authentication, environment isolation, capacity,
unknown fields, forwarder retries/rotation and SSE cursors. Training-dependent
cloud tests, full pretrained operational-feature parity, real endpoint integration,
load acceptance tests and scientific results remain explicitly outstanding.

### Session 02 — canonical matrix launched (2026-11-11 14:43 UTC)

Plan validated against repo/S3/AWS. Project ceiling USD 100 includes ~USD 85 prior
spend; ~USD 15 remains (user-confirmed; a second account with USD 200 is offered
once exhausted). AWS credits (USD 114.72) are not the project allowance.
Historical LANL auth standings confirm base TGN is missing (pending); among
label-free models base TGN leads on synthetic, and supervised XGBoost dominates
LANL with a training-label advantage. The proposed model is the learned-fusion
hybrid (frozen attention-TGN + GRU experts, learned convex gate), not the mean
control; its designed edge is completed-flow context (the untested 007 matrix).

- Added `--models` subset + clean deadline interrupt (exit 75) to
  `cloud/phase2/run_matrix.py` and a four-process parallel driver
  `run_canonical_parallel.sh` (disjoint content-addressed caches; runset identity
  is the full four-model set). New cloud test covers subset validation.
- Launched `i-00742f179249c2292` (c7i.2xlarge, us-east-1) with UserData bootstrap:
  verification gate then canonical matrix on LANL auth, seeds 42-46. Source zip
  SHA-256 `512753491809013fc93ce5f7b68f93fde9aa36d47cc704a0b084712bd3a0a3bb`.
  Hard terminate at 360 min; training deadline at +320 min; auto-terminate on
  completion. Ceiling USD 2.50. Evidence under
  `s3://mlcha-2026-908768512420/latmove/phase2-20261111/session-02/`.
- Cloud bootstrap ready and `pytest tests/phase2` passed (provenance gate);
  four ablation models training in parallel. Expected completion ~19:30-20:30 UTC.
- Manuscript: `paper/phase2/main.tex` staged draft with the two verified stable
  sections (registered ablation protocol; streaming detection system with measured
  acceptance table) written and compiled to a clean 3-page PDF (xelatex+bibtex).
  Offline ablation results/discussion are appended after the matrix.

Pending: session-02 results + hash audit; historical auth resume (star_tgn, v2,
graphsage, official_tgn) with official-reference fingerprint audit; >=5 held-out
lab sessions across multiple days; flow matrix deferred to the second account;
Jev needs a separate OpenRouter/TypeSafe key (no free tier) while Qwen3-0.6B is
the owned Jev-style alternative.

### Day 3 — session 03 launched (2026-11-13 12:48 UTC)

User requested continued implementation and offered a second AWS account.
Refreshed account usage before credits is **USD 88.2406631098** (September
56.0155022343, October 22.7936004850, November 9.4315603905 estimated).
Remaining original USD 100 ceiling: **USD 11.7593368902** before this session,
billing lag and ongoing storage. Credits: **USD 111.77**. No active worker at
preflight. Earlier September query totals were incomplete relative to this refresh.

Implemented the canonical analysis/audit work unit and efficient exact weighted
AP paired bootstrap, including all three primary contrasts, marginal/family-wise
intervals and the registered 100/1,000/10,000 alert-budget sensitivity.
Audit checks archived source/protocol identity, all artifact hashes, validation
grid choices, checkpoint flags/fingerprints and paired chronological event IDs.
Missing durable optimizer/cache history is explicitly disclosed.

Launched **`i-03645e4cd00c14366`**, one `c7i.2xlarge`, with a **100-minute**
independent termination bound and **USD 1** session ceiling. Cloud verification
precedes analysis; no new training. Source archive SHA-256:
`a1e16a8bbe644cf49b7ed4cc3c3a131398cb8127e3e03e8ce274b5e5a31a0a2e`.
See `session-03.md` for the durable evidence prefix and verification status.
Second-account requirements are in `aws-second-account.md`; credentials should
be configured locally under a named CLI profile, never pasted into chat.

### Session 03 verified canonical evidence

Successful analysis is mirrored at `evidence/session-03/analysis/`:
**20 audited runs**, **60 operating-point rows** (three budgets x 20 runs),
and **three paired AP contrasts**. Cloud verification: **33 tests passed**;
scoped Ruff passed. Original archived source/protocol hashes, runset identity,
validation selection, every recorded artifact hash, frozen checkpoint flags and
fingerprints, chronological event identities, scalar metrics and full PR curves
were verified. All bootstrap contrasts used 2,000 paired replicates, nine day
blocks and five seeds, with zero no-positive replicates.

| Variant | Mean test AP | Recall at validation-selected 1,000/M | Mean observed test alerts/M |
|---|---:|---:|---:|
| Base TGN | 0.001404 | 0.036 | 38,178.8 |
| No memory | 0.000696 | 0.008 | 20,382.3 |
| No time | 0.006163 | 0.068 | 10,608.3 |
| No edge features | 0.018521 | 0.144 | 748.7 |

No-edge-minus-base AP difference **0.017118**: marginal 95% interval
**[0.000573, 0.054266]**, multiplicity-adjusted family-wise bounds
**[-0.002268, 0.063376]**. **All three family-wise intervals include zero.**
Thus earlier session-02 language about a "robust" memory component describes
the observed mean ordering, not statistically established superiority. No-edge
is promising on descriptive ranking/operating-point evidence, but none of the
three prespecified component contrasts is conclusive under this family-wise
interpretation. Test thresholds were never refitted.

The Day-1 expected-run inventory is labeled as a snapshot and points to the
new canonical audit. Historical incomplete work remains 27 authentication runs
and 75 flow runs; full optimizer/reference provenance and independent held-out
lab evaluation remain outstanding. Canonical final-cache optimizer history was
not durably mirrored and is disclosed rather than reconstructed.

Two verifier integration fixes were logged in `session-03.md`; all old sources
and failed-attempt logs remain preserved. The analysis passed on attempt 03;
the staged paper required an additional legacy TeX font package. Its cloud-only
completion runs on a separate lightweight `c7i.large` under the same aggregate
USD 1 session ceiling.

### Session 03 delivery complete

Cloud-only paper completion passed at **2026-11-13 13:15:34 UTC**. The updated
**3-page staged manuscript** is `paper/phase2/main.pdf`, with its editable
cloud-generated canonical result section and hashed `paper-receipt.json`.
All three cloud-rendered pages were inspected; results tables and content are
readable. Full logs/text/previews are in `evidence/session-03/paper-complete/`.
PDF SHA-256:
`008b4bdf552092dc8ca6e3de321932f9dfdec286f98d44e0a651df073eb564db`.

Closing AWS query: **no active/stopped workers**, credits still USD 111.77
(billing lag). Aggregate session ceiling USD 1 retained; exact cost is pending
billing visibility. All statistical verification and PDF compilation/rendering
ran on AWS. Source edits, packaging, control-plane calls and evidence downloads
used the checkout. Next dependency: second-account profile and confirmed
allowance/quota, followed by bounded historical auth/flow work and independent
held-out sessions after registered serving selection.

## Day 4 — 2026-11-14

### Account reconciliation (no compute spent)

The user supplied several additional accounts. All but one are unusable for the
bounded runner:

| Account | Status | Blocker |
|---|---|---|
| `908768512420` (original, `default`) | standalone, works | none; preserve ~USD 9 cash, credits absorb compute |
| `126679582944` (college org) | org member | SCP `p-234jtfqo` denies `ec2:RunInstances`/`s3:CreateBucket` |
| `768801479816`, `609022620015` (gmail org) | org members | SCP `p-z60331y8`/`p-yj3p6pqn` deny the same; root-level, inherited by every new member |
| `103832245429` (`ggwp`, profile `latmove5`) | **standalone, works** | 2025 AWS Free Tier; upgraded to paid this session |

An SCP is an organization ceiling that no IAM policy overrides; only the org
management account can detach it. The college/gmail org accounts cannot run the
CLI runner. The original account is standalone and verified able to launch.

### Flow-matrix session staged on `103832245429`

The proposed learned-fusion hybrid's win path is the flow-augmented matrix: the
prepared LANL flow sample (positives 598/52/50; events 100598/100052/250050)
populates `flow_coverage_index`, which is zero on the auth-only canonical set.
Session-02 canonical ablations used this same enriched sample with auth features
only (dataset hash `5e296cc9…`), so the flow run is the registered flow-augmented
contrast against the no-flow control.

Provisioned on `latmove5`: evidence bucket `latmove-flow-103832245429` (public
access blocked), worker role/instance-profile `latmove-worker` (S3 + SSM),
no-ingress security group `sg-0e5b012459bab15e7`. Source bundle
`source.zip` (300 files, SHA-256 `a9919dfea76cb37b78aff789e18b7f2aeaa351d4a8d7576c9f7d6d939f30d489`)
and the prepared flow splits (`005-prepare-flow/lanl-flow`, completed in the
original account) were copied to the new bucket. Bootstrap
`.build/flow-session/bootstrap_flow.sh`: 360-minute independent hard timer,
terminate-on-shutdown, 30-second S3 evidence sync, SHA-256 source gate, import
smoke gate, `STAR_TGN_DEADLINE = start + 19200`. Focused first pass:
`--seeds 42 --models tgn_attn,gru,tgn,xgboost_supervised,rarity,isolation_forest`
(the five hybrid variants are generated from the `tgn_attn`+`gru` experts), then
resume to seeds 42–46 and the full model set.

Quotas: standard on-demand vCPU = 8 (covers `c7i.2xlarge`); G/VT GPU quota was 0,
increase to 8 vCPU requested (`a63aadaa625941d294b754839ee06c01eXJsldnl`, PENDING)
for the later Qwen3-0.6B typed-decision study. A scoped `latmove-ops-read` inline
policy grants `ggwp` service-quotas/cost/budget read for monitoring.

**Launch blocker:** `RunInstances` returns `PendingVerification` — AWS is
validating the new account's us-east-1 resource access (email notification,
minutes to ~4 hours). The launch config `.build/flow-session/launch.json` is
ready; launch resumes the moment verification clears. No instance is running.

### Flow session launched (verification cleared)

AWS emailed "Your Request For Accessing AWS Resources Has Been Validated" at
~13:57 IST. A subsequent `VcpuLimitExceeded` showed the applied standard vCPU
limit is 4 (below the quota default of 8), so the launch uses `c7i.xlarge`
(4 vCPU, 8 GiB) — the runner is single-threaded, so per-core speed matches
`c7i.2xlarge`. A standard-vCPU increase to 16 was requested
(`e84e41da164e4c4cbd506ace7a0e02cb2vEakS1l`, PENDING) for later parallel runs.

Instance `i-05940e3b36e9525e6` (`c7i.xlarge`) launched **2026-11-14 08:31:45 UTC
(14:01 IST)**, state running. Hard backstop 360 min (~20:03 IST); training
deadline start+19200 s (~19:23 IST) then final sync and terminate-on-shutdown.
Evidence syncs to `s3://latmove-flow-103832245429/flow-session/evidence/` every
30 s. Focused first pass seed 42; resume to 42–46 and full model set afterwards.

## Day 5 — 2026-11-15

### User budget and actual flow state

User requested continuation after another model's account setup/flow launch.
Confirmed **USD 100 total on the new account**, including its first run (this
supersedes the initial USD 4-only reply in this conversation).

The saved flow driver ended at its deadline; S3 holds four completed attention
experts, four completed GRU experts, one completed base TGN and one interrupted
base-TGN optimizer checkpoint. Both expert selections are saved. **Zero final
run markers/hybrid predictions exist**: the runner had not passed the initial
all-model grid-search phase. No hybrid win/loss can yet be reported.

Discovered the prior periodic sync script's `$S3` was not exported to its systemd
service. Foreground final sync saved the checkpoints, but the promised periodic
upload path was not valid in the staged bootstrap.

### New implementation staged

- `cloud/phase2/flow_continue.py`: original ZIP/source imports pinned; isolated
  legacy cache; planned signature/fingerprint audit before resume; cached
  attention/GRU/hybrid comparison first, then base TGN/static controls, seeds 42-46.
- Focused inventory **55 runs**, with the remaining four historical methods
  explicitly deferred; no claim that the original 75-run flow set is complete.
- `flow_sync.py`: immutable hashed blobs, commit-last manifest/pointer, withheld
  mixed completion markers, verified restore and retryable periodic publication.
- Regression tests cover failed-upload recovery, corruption rejection, unsafe
  restore paths, optimizer compatibility, mean/hybrid artifact audit and the
  computation order/return-code distinction. **Execution remains pending.**
- Six-hour continuation envelope: USD 4 session reservation inside the new
  USD 100 total, shutdown at +360 min, trainer deadline +320, process cutoff +325.
  The refreshed `c7i.xlarge` quote is USD 0.1785/hour before storage/API overhead.

### Launch blocker (no instances created)

STS and S3 work. IAM launch dry-run passed, but the actual new-account EC2
request returned **`Blocked: This account is currently blocked and not recognized
as a valid account`**. Standard vCPU request to 16 and GPU request to 8 remain
`CASE_OPENED`; quota approval is not the current account-level resolution.

A bounded **verification-only** attempt in the original approved account also
returned the same **`Blocked`** error. **Neither attempt launched an instance.**
Do not retry other accounts or claim the new checks passed. The user must resolve
the relevant AWS account-verification notice/support case; see
`flow-session-02.md` for the exact handoff and commands.

Original-account refreshed pre-credit usage: **USD 88.3515251172**, remaining
**USD 11.6484748828** before lag/overhead. New-account Cost Explorer data is
unavailable and credit-balance permission is missing; zero-spend Budget values
are not treated as measured available credit. Staging transfers/storage may
incur small ordinary charges; no compute was started in this continuation.

All runtime verification remains cloud-only. Source/controller archives and
cache copies are staged in S3 for the first unblocked session. Saved original
results, trainers and cache prefix remain intact.

### Online-only replanning — latest user decision

The user reported account suspension and requested a plan using Colab, Kaggle
and initially the laptop; the final steering was **"leave local only online"**.
The active plan is now `phase2_online_only_plan_2026-11-15.md`:
Kaggle/Colab for all runtime work, browser/file transfer on the laptop, no AWS.
The user also requested large patches be split into parts; the plan was written
in separate sections and the handoffs updated separately.

File inspection confirmed locally available prepared flow splits/source ZIP,
ten optimizer checkpoints/nine experts in the temporary transfer cache, saved
expert selections and twenty canonical public completion markers/predictions.
No new hash/checkpoint verification or model execution was performed for the
plan. Immediate priority is a durable copy of the temporary cache and a verified
private notebook upload.

The serving metadata folder lacks `model.pt`; its recorded hash matches the
receipt for `.build/phase2-evidence/tgn-s42-model.pt`. Reassembly and byte/hash
verification belong to the first online prototype task. Canonical public result
mirrors do not establish that their full weights are available locally.

Research sequence: verified cached seed-42 comparison → 35-run five-seed core
flow set → budget/quota-dependent 55-run controls and matched auth-only evidence.
Notebook inference/stream recovery and manuscript work proceed alongside this.
New real held-out Wazuh sessions require an authorized remote source; their
absence remains explicit. Optional Qwen is timeboxed after core progress.

Free notebook availability is not guaranteed; use bounded tasks and verified
durable archives, with measured CPU/GPU selection. No notebook was uploaded or
started by this plan revision. No AWS request or local training/test was made.
The frozen scientific protocol was preserved; platform changes are recorded
separately in `runtime-amendment-2026-11-15.md`.

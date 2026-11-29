# Phase 2 revised plan — Kaggle and Colab only

- **Effective date:** 15 November 2026.
- **Latest user instruction:** "leave local only online"; use Kaggle and Colab.
- **Execution scope:** training, preprocessing, calibration, inference experiments,
  testing, analysis and document compilation run in hosted notebooks.
- **Laptop role:** browser access, source editing and transfer/storage of artifacts.
  No local CPU/GPU training, model execution, lab hosting or benchmarks.
- **AWS:** removed from execution, storage dependencies and completion criteria.
- **Status:** portable notebooks/controller packaged; Kaggle verification and
  fresh-session saved-output recovery passed. See `docs/phase2/online-only-handoff.md`
  for commands, versions, receipts and the prepared seed-42 core task.
- **Target:** retain 8 December 2026 as the planning target, subject to the first
  measured notebook sessions and available quotas. This is not a runtime guarantee.

This plan supersedes the infrastructure, scheduling and budget sections of
`phase2_astra_plan_2026-11-11.md` and the AWS continuation handoffs. Scientific
selection rules remain in the frozen `docs/phase2/research-protocol.md`; the
separate runtime amendment records this platform change without altering that
file's historical hash. The user's later online-only instruction supersedes the
earlier request to use the laptop GPU/CPU and the temporary cancellation of Kaggle.

## 1. Deliverables and priority

1. **Reproducible research evidence:** preserve completed canonical ablations,
   finish useful flow comparisons and report uncertainty and operating points.
2. **Complete staged-to-final manuscript:** methods, results, limitations,
   bibliography, figures, tables and an editable/PDF release linked to artifacts.
3. **Notebook-executed streaming prototype:** actual frozen model inference,
   ordering, journal/recovery, evidence and an in-notebook viewer. Replay stays
   visibly labeled; fresh real-log inference requires an available remote source.
4. **Conditional real integration/session evaluation:** use an authorized remote
   logging environment if one is available. Preserve the earlier measured Wazuh
   evidence; new real sessions are a dependency, not something notebook replay proves.
5. **Optional Qwen3-0.6B study:** only after the core comparisons and prototype
   work. No paid Jev API is needed for the core delivery.

Priority: artifact recovery → portable verification → five-seed core comparison
→ notebook prototype/paper → matched flow sensitivity → optional text model.
Results can favor the hybrid, exact mean, GRU, TGN or another control.

## 2. What we already have without accessing AWS

Inventory below was checked by file/directory inspection on 15 November. Presence
does not replace the first notebook's hash, signature and checkpoint checks.

| Asset | Available location | Use / caveat |
|---|---|---|
| Prepared LANL flow train/validation/test + manifest | `.build/flow-session/lanl-flow/` | Upload these prepared splits; no raw LANL re-download needed for the first run. |
| Original flow training source ZIP | `.build/flow-session/source.zip` | Recorded SHA-256 `a9919dfea76cb37b78aff789e18b7f2aeaa351d4a8d7576c9f7d6d939f30d489`; verify in notebook. |
| Ten optimizer checkpoints and nine exported experts | `C:\Users\nitro\AppData\Local\Temp\opencode\flow-check-inputs\cache\` | Four attention-TGN + four GRU candidates complete; one base TGN complete and another interrupted. Temporary storage needs a durable copy first. |
| Expert selections and prepared protocol | `C:\Users\nitro\AppData\Local\Temp\opencode\flow-check-inputs\results\lanl-flow\` | Includes attention/GRU selections and partial TGN trials. No final flow/hybrid predictions exist. |
| Canonical 20-run public prediction mirror | `.build/phase2-session02/results/` | Twenty completion markers are present. Inspected run directories contain public predictions/metrics, not full checkpoint archives. |
| Audited canonical analysis | `docs/phase2/evidence/session-03/analysis/` | Existing 20-run audit, three paired contrasts and 60 budget rows. Preserve previous verification receipts. |
| Trained engineering checkpoint | `.build/phase2-evidence/tgn-s42-model.pt` | Existing receipt records SHA-256 `42c5bc4cca174146189ae77bf0f7a2131840c8b216ad26e0fc5c573d9ddbae65`. |
| Serving vocabulary/scaling/threshold and receipt | `docs/phase2/evidence/session-01/trained-bundle/` | `model.pt` is absent from this folder; the separate checkpoint above has the matching recorded hash. Reassemble and verify online. |
| Existing prototype evidence and paper | `docs/phase2/evidence/session-01/`, `paper/phase2/` | Keep operational measurements separate from detection effectiveness. |
| Partial synthetic public artifacts | `artifacts/star-v3/004-synthetic/` | Audit actual coverage; do not assume all historical 600 runs are mirrored. |
| Older LANL processed data | `data/processed/lanl/` | Different historical subset may be present; never substitute it for v3 by filename alone. |

**First preservation action:** copy the temporary cache and selections into a
durable project archive and upload a second private copy to Google Drive or a
private Kaggle Dataset. Copying/packaging files is permitted; no training is
required on the laptop. Do not delete temporary originals until remote hashes
and restore have been checked. Do not include credentials CSVs or `.aws/` files.

The source/data/cache above are enough to attempt the focused flow resume.
Historical authentication checkpoints, canonical weights and complete raw-flow
archives are not assumed available. Missing items get an explicit disposition.

## 3. Work allocation

| Platform | Primary job | Execution policy |
|---|---|---|
| **Kaggle CPU notebook** | First archived flow resume, CPU baselines, provenance tests and prediction regeneration | Use the CPU implementation initially; do not consume GPU quota for a CPU-only runner. |
| **Kaggle GPU notebook** | Final independent model/seed tasks that demonstrate a measured GPU benefit | Record assigned hardware and available quota; use one supported GPU per task initially. |
| **Colab** | Interactive debugging, resume/parity checks, notebook inference demonstration and supplemental training | Select CPU/GPU according to the measured task; persist checkpoints outside the runtime. |
| **Google Drive / private Kaggle Dataset versions** | Input and checkpoint transport, durable evidence and result releases | Immutable versions/archives with hashes; neither runtime disk nor notebook source alone is a backup. |
| **Laptop browser/filesystem** | Upload inputs, open notebooks, download completed evidence | No research/model compute or local service hosting. |

Use Kaggle and Colab within their normal quotas. Their availability is not a
guaranteed pool of GPU hours; record the actual allocation shown by each account.
Colab's published FAQ says resource availability, idle timeouts and runtime
limits vary. Kaggle limits must be checked in the user's notebook/account UI;
the documentation fetch did not expose a reliable quota table for this plan.

The current flow runner explicitly constructs CPU models and contains Python
per-event loops. A GPU selector in the notebook does not accelerate this code.
The first compatibility run stays on CPU. A separately versioned device-aware
runner is promoted only after numerical/resume checks and a timed pilot.

## 4. Notebook and storage design

### Inputs and cells

Each platform notebook will have the same visible stages:

1. Show platform, Python/PyTorch/CUDA versions, RAM, disk and assigned task IDs.
2. Load a private input archive from a mounted Kaggle Dataset or Google Drive.
3. Verify source/data/cache hashes, then extract into the runtime's fast disk.
4. Prepare an isolated, pinned environment and check dependency compatibility.
5. Run focused tests and a real checkpoint audit **before research execution**.
6. Restore the last complete snapshot; show what is complete, partial or missing.
7. Run one bounded work unit with measured progress and checkpoint receipts.
8. Export a hashed checkpoint/results archive and verify the durable destination.
9. Show a truthful status: complete, interrupted, failed or pending.

Kaggle inputs under `/kaggle/input/` are treated as read-only. Active work uses
`/kaggle/working/`; saved outputs must be captured in a notebook version or
exported, and then tested as inputs to a fresh session. On Colab, work under
`/content/`; copy complete archives to Drive instead of training directly against
thousands of small Drive files. Google authorization stays in the notebook UI.

### Checkpoint durability

- Keep optimizer, weights, model/feature state, RNG and sampler state, epoch,
  batch cursor, validation selection, source/data identity and accumulated time.
- Write complete snapshots on the runtime disk, then copy an immutable archive
  to durable storage. Publish its small completion manifest only after verifying
  the uploaded bytes. Retain at least the preceding valid generation.
- Start with export at completed stages/epochs and a target interval around
  five minutes where measured copy cost permits. Record actual recovery-point
  age; a target interval is not a guarantee of recoverability.
- Verify Kaggle's chosen persistence/export mechanism in an interrupted pilot.
  If durable mid-run export is unavailable, shorten the task to a tested saved
  version, or use Colab+Drive. A callback saving to ephemeral disk is insufficient.
- Plan the first notebook job for at most 90 minutes, with at least 15 minutes
  reserved for export. After measurement, use 2–3 hour chunks only where the
  current platform allocation supports them. Platform termination can occur earlier.
- Closing the browser/laptop is not treated as an EC2-style availability promise.
  Use the platform's supported execution mode and verified durable checkpoints.

## 5. Research rules that remain binding

Keep the registered partitions, labels, seeds 42–46, four-point validation grid,
20-epoch upper bound/patience three, score-before-observe/equal-time grouping,
and validation-only thresholds. Budget sensitivity remains 100/1,000/10,000
alerts per million. Historical test data remains retrospective.

Existing CPU caches resume with their original source/configuration and isolated
cache namespace. Record provider, device and dependencies independently of
scientific run identity. Changing device/precision/trainer is an explicit
portability revision; do not silently mix it into an archived experiment.
If dependency versions cannot be reproduced, perform compatibility tests and
label the new environment/revision; refit the registered set if comparability
cannot be established. Never silently relax integrity or numerical checks.

Parallelism is by independent model/seed work unit. Keep chronological events
within one state-owning task. Do not split one temporal stream across notebooks,
reuse one mutable cache concurrently or count duplicate executions as new runs.
Fit the seed-42 selections once, freeze them and distribute them with hashes.

## 6. Experiment sequence and scope

### A. Preserve and reuse the completed canonical evidence

The base TGN plus no-memory/no-time/no-edge variants already have a verified
five-seed prediction analysis (20 runs). Reuse those audited predictions and
receipts; do not repeat training solely because the provider changed. Rechecking
the public mirror does not constitute a fresh checkpoint audit where weights
are absent. If a canonical checkpoint is needed for serving and unavailable,
register its reproduction separately rather than inventing a recovered weight.

The earlier result remains descriptive: no-edge features had the highest mean
AP; all three multiplicity-adjusted ablation contrasts included zero.

### B. Get the first flow comparison from cached experts

1. Audit the ten saved optimizer checkpoints against the prepared flow input.
2. Reuse seed-42 attention-TGN and GRU selection results when signatures match.
3. Export both experts, train the registered fusion-head grid and export the
   learned hybrid, exact same-expert mean and three hybrid ablations.
4. Verify predictions, thresholds, hashes, expert fingerprints and exact mean
   arithmetic. Report all seven outputs, including unfavorable results.

This is an **engineering/pilot milestone**, not five-seed confirmation. The old
five-hour run had not produced final flow predictions; its timings include
expert selection and cannot be used as a reliable estimate of this cached stage.

### C. Finish the five-seed core flow matrix

The core is **7 methods × 5 seeds = 35 final runs**:

- Attention-TGN and GRU.
- Learned-fusion hybrid and exact same-expert mean.
- Hybrid without risk, path context or sequence.

Resume interrupted work; schedule remaining seeds as disjoint jobs with the
frozen seed-42 choices. Calculate paired hybrid-versus-mean uncertainty only
after aligned final predictions exist. Use the registered temporal blocks and
report per-seed behavior, actual false-alert counts and threshold transfer.

### D. Add controls and the actual flow-benefit comparison

- Extend to the previously planned **55-run focused flow set** by adding base
  TGN, supervised XGBoost, rarity and Isolation Forest across five seeds. Timebox
  based on the pilot; record resource-driven omissions explicitly.
- STAR v1/v2, GraphSAGE and official-reference flow runs remain deferred. The
  original 75-run flow matrix is not a completion claim for the focused set.
- A claim that completed flows help needs a **matched auth-only comparison**,
  using identical authentication events, seeds and compatible trainer/protocol.
  Do not compare the flow hybrid to canonical base-TGN ablations and call that
  a controlled flow effect.
- First inventory available auth-only artifacts. If prepared auth-v3 is missing,
  an auth-only projection of the saved flow splits may be constructed online
  using the original authentication fields/features, with an explicit derived
  manifest and new identity. Verify row IDs/labels/times against the parent;
  do not assign the historical dataset hash by assertion. Register required
  auth-only expert/hybrid runs before launching them.
- Completed-flow coverage is sparse in the saved manifest: approximately 6.00%
  train, 2.61% validation and 0.59% test for 1,800-second matching. Report it;
  use of flow features does not guarantee a model improvement.

### E. Optional Qwen study

Only after the core is stable: pin Qwen3-0.6B/tokenizer, use a Kaggle/Colab GPU
when available, establish an untuned typed-output baseline, then decide whether
a small frozen-head or LoRA experiment is worthwhile. Use development windows
only for fitting and prompts; preserve separate held-out sessions and record
real latency/calibration. At most two configurations and two working days;
defer by 4 December if it would delay the main paper/prototype.

## 7. Online prototype and the real-log dependency

Reassemble the engineering bundle in a hosted notebook from its saved metadata
and the separate matching checkpoint. Verify its actual weight/bundle hashes,
fresh-state initialization and score parity before using it. It is an existing
engineering bundle, not a newly selected deployment winner.

Run the stream engine and API checks within the notebook process, with the
SQLite journal on runtime storage and consistent snapshot exports. An in-notebook
viewer displays real computed scores, bundle identity, event/evidence graph,
backlog, warm-up and measured processing times. It is a **notebook demonstration**,
not an always-on hosted Next.js service. No laptop server is part of this plan.

Test duplicates, equal timestamps, late arrivals, crash recovery, journal/outbox
consistency and scorer-weight immutability. Re-measure notebook throughput and
latency and label its hardware; preserve the previous AWS measurements as
historical evidence rather than relabeling them as Kaggle/Colab performance.

**New real Wazuh evidence requires an authorized remote environment.** Colab and
Kaggle are notebook compute platforms, not assumed hosts for a persistent Wazuh
manager, privileged multi-host Docker lab or publicly exposed ingestion server.
If an existing remote collector is available, ingest its authorized exports or
bounded feed through the documented interface and record collection/session
provenance. Offline uploads are replay; a live feed must be demonstrated as live.

Freeze the auth-compatible serving candidate, features, threshold and warm-up
under the registered validation/latency rule before held-out collection. Target
five independently collected sessions across days, with benign administration
controls and labels stored outside model input. If no remote source is available,
deliver the notebook mechanics/replay demonstration and clearly mark new real
held-out efficacy as outstanding. Existing five-event warm-up integration
evidence does not substitute for those sessions.

## 8. Implementation batches and acceptance gates

The portable path and notebook files are now implemented; execution evidence and
remaining gates are recorded in `docs/phase2/online-only-handoff.md`.
Keep existing scientific modules and archived sources intact.

| Batch | Changes | Acceptance gate |
|---|---|---|
| 1 — Portable input package | Explicit source/data/cache/bundle archive inventory; migrate temporary cache to durable private storage | Every required uploaded file hashes correctly; a clean notebook can restore it without AWS access. |
| 2 — Provider-neutral runner | Add `runtime/portable/` adapters for paths, bounded tasks, receipts and filesystem/archive snapshots; reuse inspected flow orchestration | No S3, EC2, SSM, systemd or `/opt/star-v3` dependency in the notebook path; reject local/AWS execution targets. |
| 3 — Notebook entry points | `notebooks/kaggle_flow_resume.ipynb`, `notebooks/colab_flow_resume.ipynb`; include `.ipynb` and portable modules in packaging | Fresh session verifies inputs, environment and focused tests before training; interrupted job restores correctly. |
| 4 — Device/profile gate | Explicit CPU/CUDA configuration; online benchmark and numerical/resume tests | Promote GPU only with measured benefit and validated semantics; preserve CPU path. |
| 5 — Research and reporting | Expected-run inventory, frozen selections, per-seed exports and canonical analysis | All cited metrics regenerate from hashed predictions; incomplete rows have reasons. |
| 6 — Notebook prototype and paper | Bundle reconstruction, internal API/stream viewer, online PDF build and previews | Actual model execution and restart receipts; paper labels notebook replay/real data correctly. |

The existing `flow_continue.py`, `flow_sync.py` and new flow regression tests were
staged but never executed because launches were blocked. They are starting
material, not verified implementations. `flow_sync.py` currently needs S3;
factor its commit-last/hash logic into storage-neutral code and test the
Drive/Kaggle archive adapter separately. Shell bootstraps are historical only.

The current `require_cloud()` already recognizes Colab/Kaggle on Linux. Retain
the online-only boundary and add explicit provider metadata in the portable
entry point. Do not pretend a laptop is a cloud runtime by setting environment
flags. Native platform dependency versions must be inspected, not assumed equal
to the previous PyTorch installation.

## 9. Milestones to 8 December

Dates are planning windows. After the first complete notebook pilot, replace
estimates with measured per-stage times and actual quota availability.

| Window | Main output | Go/no-go decision |
|---|---|---|
| **15–17 Nov** | Durable input backup; private uploads; Colab/Kaggle environment probes and restore tests | Is exact CPU checkpoint resume viable? Is a remote real-log source available? |
| **18–22 Nov** | Verified seed-42 core flow results; CPU/GPU profile; notebook streaming slice; frozen selection files | Choose execution hardware from measurements and allocate remaining core tasks. |
| **23–29 Nov** | Finish 35 core flow runs where quotas permit; add controls/matched auth; regenerate paired analysis | If behind, defer optional/legacy work using predeclared resource criteria, not model ranking. |
| **30 Nov–4 Dec** | Complete available primary evidence; notebook operational evaluation; results/discussion; optional Qwen stop decision | Freeze scientific scope and disclose any incomplete comparisons/real-session shortfall. |
| **5–8 Dec** | Compile/review manuscript online; verify release archives and reproduction instructions | Every claim links to evidence; notebook restore works without AWS or local execution. |

New real held-out sessions run across the middle windows only if their remote
source and serving freeze are ready. If free-tier availability prevents the
primary matrix, publish measured progress and a revised completion estimate;
do not promise completion by buying unapproved compute or dropping bad seeds.

## 10. Cost and user setup

**Initial incremental compute subscription budget: USD 0.** Start with existing
Kaggle/Colab access. Previous AWS balances/credits are historical and unavailable
to this plan. The earlier USD 100 AWS allowance is not automatically transferred
into Colab subscriptions, compute units, storage upgrades or paid APIs.

Needed from the user during implementation:

1. A Kaggle account with notebook access; confirm accelerator eligibility/quota
   in its settings if the GPU pilot is attempted.
2. A Google account with Colab and a private Drive project folder with enough
   free space for the measured input package and at least two resume snapshots.
3. Upload/attach the prepared archives through the browser. Share notebook links
   or output receipts for continuation; keep private data/credentials out of chat.
4. If available, identify an authorized remote Wazuh/log source for new sessions.

No AWS account recovery or additional AWS credentials are prerequisites. No
local CUDA setup is needed. A paid Colab/storage option is a later, separately
approved decision only if measurements justify it.

## 11. Immediate next execution steps

1. Preserve the temporary flow cache/selections in a durable archive.
2. Build an allowlisted portable package from saved files, excluding AWS launch
   definitions, credential files and dependency caches from notebook execution.
3. Create the Colab notebook first for interactive environment/restore diagnosis,
   then the equivalent Kaggle entry point using the same controller and manifest.
4. Run hash, optimizer/resume, same-expert mean, snapshot and API tests online.
5. Complete the cached seed-42 comparison before scheduling the remaining seeds.
6. Update `docs/phase2/progress.md` with the notebook/version URL, dataset version,
   runtime receipt, snapshot destination, measured timings and remaining tasks.

This plan revision does not start training, upload notebooks or claim that the
new portable path has passed tests. Source edits and file inspection performed
to write it are not model execution.

## 12. Reference points

- Frozen scientific protocol: `docs/phase2/research-protocol.md`.
- Runtime amendment: `docs/phase2/runtime-amendment-2026-11-15.md`.
- Prior flow inventory: `docs/phase2/flow-session-02.md` (historical execution instructions).
- Existing paper: `paper/phase2/README.md`.
- Colab resource/persistence guidance: https://research.google.com/colaboratory/faq.html
- Kaggle notebook entry point: https://www.kaggle.com/docs/notebooks

Colab FAQ was consulted for this revision. Kaggle's documentation endpoint
returned only its page title to the retrieval tool; verify current limits and
output-persistence behavior in the actual account rather than quoting assumed
weekly GPU hours or a guaranteed session lifetime.

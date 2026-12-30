# Online-only execution handoff — updated 24 November 2026

> **Seed-42 complete:** all **7 core methods and 4 controls** have audited outputs.
> Controls slice 03 `supsen/latmove-flow-controls-s42-slice03-20261124/1` returned
> **0** and verified **4/4 controls**. Snapshot `c0960f36…` preserves all eleven
> seed-42 completion markers; all **306 members** passed download checks.

> **Verified coverage:** **17/55 focused, 13/35 core**, counting unique run IDs across
> preserved online audits: eleven seed-42 methods, five seed-43 core methods and
> one seed-44 attention-TGN. Five-seed
> uncertainty remains pending. The all-eleven seed-42 report
> `supsen/latmove-flow-report-seed42-complete-20261124/1` **COMPLETE / passed**:
> all **33 operating-point rows** and **seven declared report files** verified.

> **Active training:** seed-43 core slice 03
> `supsen/latmove-flow-core-s43-slice03-20261124/1`; seed-44 continuation
> `supsen/latmove-flow-core-s44-slice02-20261124/1` is also **RUNNING**. Both
> consume byte-verified snapshots from private Datasets with remote JSON readback.

> **Paper update published:** `supsen/latmove-paper-20261124/1` **COMPLETE / passed**,
> with all eleven seed-42 methods and 33 operating-point rows. All **40 build
> artifacts** passed hashes; all **five pages** passed visual review. Current PDF:
> `paper/phase2/main.pdf`, SHA-256 `6e1724e3…`. The preceding five-page release is
> preserved in `paper/phase2/releases/previous-90a3e9fccfa6/`.

> **Independent notebook probe:** `supsen/latmove-stream-probe-20261115/1`
> completed and passed all gates (3,000 generated events; exact restart parity).
> The prescribed longer check also **passed** as
> `supsen/latmove-stream-30min-20261115/1`: 18,000 events over 1,800 seconds,
> all nine acceptance gates passed, exact restart parity, zero final backlog.

**Active platforms: Kaggle and Colab.** Source edits, archive hashing and transfer
use the laptop; tests, checkpoint deserialization and research execution run online.
The scientific protocol remains `research-protocol.md` and the active plan is
`../../phase2_online_only_plan_2026-11-15.md`.

## Access and supported workflows

- Kaggle CLI **2.2.5** runs through `uv tool run --with six --from kaggle==2.2.5 kaggle`.
  The extra `six` repairs the observed missing import in its isolated installation.
- Authenticated `kernels list --mine --page-size 1` succeeded for **supsen** on
  **24 November 2026**.
  Standard token files/environment variables were initially absent; this did not
  preclude the subsequently verified authenticated CLI session.
- Supported Kaggle authentication: `kaggle auth login` (browser OAuth),
  `KAGGLE_API_TOKEN`, `~/.kaggle/access_token`, or legacy `~/.kaggle/kaggle.json`.
  Do not print access tokens. Browser sign-in and a successful authenticated CLI
  request are distinct checks; the latter succeeded here.
- Supported execution: private Dataset create/version; `kernels push` submits and
  runs a notebook; `--no-run` only saves; `status`, `files`, `output` retrieve evidence.
- Consumer Colab uses Google sign-in, Upload notebook, and `drive.mount()` approval
  in the notebook. The PyPI `colab-cli` 2.2.5 is a third-party Drive-sync utility,
  not an official headless consumer-Colab execution interface.
- Google's documented `gcloud colab executions create` / `schedules create` are
  **Colab Enterprise** workflows requiring a Cloud project, IAM, runtime templates
  and Cloud Storage. They are outside this USD 0 consumer-notebook plan.

## Latest continuation — checked 24 November, 13:16 UTC

Seed-43 slice 02 is provider **COMPLETE / research INTERRUPTED (124)**. Final
snapshot SHA-256:
`02f767af9ed43fde73e0e74040d8288b76b2ed3ef91dde103fad2a2fc80f9cf2`.
All **321 members** passed transfer integrity checks. It preserves **five seed-43
completion markers**: attention-TGN, GRU, exact mean, learned hybrid and no-risk.
The no-path head started and the no-sequence output remains missing. The embedded
one-run stage audit predates the four new markers; the fresh hosted report has
now verified all five available seed-43 methods. Evidence:
`evidence/notebook-20261115/core-s43-slice02/`.

Seed-44 slice 01 is provider **COMPLETE / research INTERRUPTED (75)**. Final
snapshot SHA-256:
`4ef74785d976cd625dd6fcb2be95b63768ba9f90eee438057e3c46745499db32`.
All **311 members** passed transfer integrity checks. Its online stage audit
verified **1/7 methods**, attention-TGN: AP **0.001231759327**, recall **0.00**,
FP **2,535**, FP/M negative-labeled **10,140** at the validation-selected 1,000/M
threshold. GRU progress reached epoch 6 in the saved log. Evidence:
`evidence/notebook-20261115/core-s44-slice01/`.

Both slices repeated the 59 phase-2 and 13 archived-source tests. Seed-43 timings
were 11.20 s / 1.10 s; seed-44 timings were 15.66 s / 1.13 s. The three frozen
seed-42 core selections are preserved. The new report raises unique verified
coverage to **17/55 focused, 13/35 core**.

Read-only audit `supsen/latmove-flow-report-s43-slice02-20261124/1`
**COMPLETE / passed**: seven inherited seed-42 core runs and five seed-43 runs,
all **36 operating-point rows**, all **seven declared report files** hash-verified.
Evidence: `evidence/notebook-20261115/flow-report-s43-slice02/`. Repeated suites:
59 phase-2 tests (14.07 s) and 13 archived-source regressions (1.15 s).

| Audited seed-43 method | AP | Recall at validation-selected 1,000/M | False alerts | FP/M negative-labeled |
|---|---:|---:|---:|---:|
| Attention-TGN | 0.000366 | 0.00 | 14616 | 58464 |
| GRU | 0.007646 | 0.04 | 492 | 1968 |
| Exact expert mean | 0.002558 | 0.00 | 96 | 384 |
| Learned hybrid | 0.000862 | 0.04 | 12229 | 48916 |
| Hybrid without risk | 0.000876 | 0.04 | 12252 | 49008 |

The hybrid-minus-mean AP difference is **-0.001696086615** at seed 43, compared
with **+0.000471623714** at seed 42. The seed-42 gain does not repeat in this
second seed; no superiority claim follows. Five-seed paired uncertainty is pending.

| Active task | Kernel version | Package | Private Dataset |
|---|---|---|---|
| Core seed-43 slice 03 | `supsen/latmove-flow-core-s43-slice03-20261124/1` | `artifacts/portable/flow-core-s43-slice03-v1/` | `supsen/latmove-flow-core-s43-snapshots-20261124/3` |
| Core seed-44 slice 02 | `supsen/latmove-flow-core-s44-slice02-20261124/1` | `artifacts/portable/flow-core-s44-slice02-v1/` | `supsen/latmove-flow-core-s44-snapshots-20261124/1` |
| Completed seed-43 slice-02 audit | `supsen/latmove-flow-report-s43-slice02-20261124/1` | `artifacts/portable/flow-report-s43-slice02-v1/` | `supsen/latmove-flow-core-s43-snapshots-20261124/3` |

The two training tasks are **RUNNING**; the report is **COMPLETE**. Dataset
manifests and both pointer files passed
remote byte readback; both five-file inventories and archive sizes match.
Seed-43 manifest SHA-256:
`d11410311b95af8f1484d698b48d044cb40d9f690480a92610b3c8e225ec4a0a`.
Seed-44 manifest SHA-256:
`0209c5895b814c0b17848f11b55a29af8d42ef18b2d3cda2f75c1afaa745f61c`.
Receipts: `evidence/notebook-20261115/core-s43-dataset-v3.json` and
`core-s44-dataset-v1.json` in the same directory.

The two training tasks retain independent mutable state, CPU/single-threaded
execution, 180-minute envelopes and 11,100-second provider limits. The report
used a 30-minute verification envelope / 2,700-second provider limit. Retrieve
each training output as it finishes.
Resume incomplete stages; use freed slots for the prepared seed-45/46 tasks.
The published PDF captures complete seed-42 evidence; later-seed results enter
the next release only after their online audits.

## Completed seed-42 publication and earlier continuation — 24 November

Controls slice 03 finished successfully in about **17.7 minutes** of controller
work: return **0**, all four requested controls audited, no pending control.
Its final snapshot SHA-256 is
`c0960f36accd214ff0df33b3c42d37fcaeb500b5392528e222dc365c79e5a86b`;
all **306 members** passed hash/size/inventory/identity verification. The snapshot
contains all seven previously audited core outputs and all four controls.
Receipts: `evidence/notebook-20261115/controls-s42-slice03/`. It repeated **59
phase-2 tests** (13.07 s) and **13 archived-source regressions** (1.02 s).

The separate slice-02 report `supsen/latmove-flow-report-controls-slice02-20261124/1`
**COMPLETE / passed**: ten available primary-lineage runs, including base TGN,
and all **30 operating-point rows** verified; all **seven declared report files**
passed transfer hashes. Base TGN AP is **0.001870619126**, recall **0.00**, FP
**776**, FP/M negative-labeled **3,104** at the validation-selected 1,000/M rule.
Report: `evidence/notebook-20261115/flow-report-controls-slice02/`. Its verification
snapshot `f28ce0e0…` and all **298 members** passed download checks; receipts:
`evidence/notebook-20261115/controls-s42-slice02-audit/`. Repeated suites: **59
phase-2 tests** (14.88 s), **13 archived-source regressions** (1.11 s).

Seed-43 continuation version 1 **failed before research execution** at the strict
pointer/manifest assertion. Remote readback showed `core-latest.json` in its new
Dataset contained the controls pointer `1701ba5b…` instead of `35337db3…` despite
matching file names/sizes. The rejected Dataset `/1` and failure log remain
recorded in `evidence/notebook-20261115/core-s43-pointer-recovery.json`.
The replacement uses unique pointer filenames, a serialized upload and remote
byte readback of both pointers and the manifest. Dataset
`supsen/latmove-flow-core-s43-snapshots-20261124/2` is **READY**; manifest SHA-256
`17a1a4ffd2b99746b121c1c6c2f81e213c0a4f7a045692740668f1bc23da301b`.
All three remote JSON hashes match. The repaired notebook version **2** is running.

Completed seed-42 state is preserved in private branch Dataset
`supsen/latmove-flow-branches-20261121/5`, **READY**, package
`artifacts/portable/flow-branches-v7/`. Manifest SHA-256:
`399d01930f544bbeab40e80c64f46e7855e8a7b02c98b00f033c5933dfc4e97b`.
It also uses unique pointer filenames; the remote manifest and both pointers
passed byte readback. The all-eleven report consumes its primary snapshot directly.
Dataset receipts: `evidence/notebook-20261115/branch-dataset-v5.json` and
`core-s43-dataset-v2.json` in the same directory.

The complete seed-42 report **passed**, auditing all **11 methods** and all **33
registered operating-point rows**. Seven report files passed download hashes;
current report: `evidence/notebook-20261115/flow-report-seed42-complete/`.
It repeated **59 phase-2 tests** (14.32 s) and **13 archived-source regressions**
(1.08 s), verified checkpoint/selection identities, regenerated metrics and
validation thresholds, and checked same-expert/mean arithmetic. Its eleven
seed-42 runs plus the separately audited seed-43 attention-TGN give **12/55
focused runs, 8/35 core runs**. Five-seed uncertainty remains pending.

| Current task | Kernel version | Package | Status |
|---|---|---|---|
| Core seed-43 slice 02 | `supsen/latmove-flow-core-s43-slice02-20261124/2` | `artifacts/portable/flow-core-s43-slice02-v2/` | INTERRUPTED (124) |
| Core seed 44 | `supsen/latmove-flow-core-s44-20261124/1` | `artifacts/portable/flow-core-s44-v1/` | INTERRUPTED (75) |
| Complete seed-42 report | `supsen/latmove-flow-report-seed42-complete-20261124/1` | `artifacts/portable/flow-report-controls-slice03-v1/` | COMPLETE / passed |

Seed 44 filled the controls task's freed slot and pins branch Dataset `/4`, the
verified `1701ba5b…` primary snapshot, original input release 3 and the three
frozen core selections. Seed 43 pins its repaired Dataset `/2`. Both retain
**180-minute controller / 11,100-second provider bounds**, independent state,
CPU/single-threaded execution and at most two concurrent training tasks.
The report has a 30-minute envelope and 2,700-second provider limit.

For future core seeds, keep using the verified three-record audit
`evidence/notebook-20261115/flow-report-core7-s42/selection-audit.json` with
`--frozen-selections`. New control reports also contain a fourth base-TGN record;
the core pin loader requires exactly attention-TGN, GRU and hybrid.

Seeds 45 and 46 are prepared in `artifacts/portable/flow-core-s45-v1/` and
`artifacts/portable/flow-core-s46-v1/`, pinned to the complete seed-42 branch `/5`
and the verified three frozen selections. They are **not submitted**. Their
submission gate is a free training slot, keeping at most two concurrent tasks.

Next retrieve the seed-43/44 final snapshots when their tasks finish. Count newly
audited unique predictions, resume any incomplete stages and submit the next
prepared seed when a slot is free. New static exports retain
their own runtime metadata; use the complete primary lineage directly for the
next report and paper update.

## Recovered slices and initial resubmission — 24 November, 08:14 UTC

Both prior training tasks reached their bounded cutoff and preserved final
archives. Controls slice 02 returned **124**; snapshot SHA-256
`1701ba5bcb6d6e41ac286d75bb6813897daabd1aecbdc6c176076649fc43b845`
and all **279 members** passed download checks. All four base-TGN grid trials
finished, choosing hidden dimension 64 / learning rate 0.003 on validation only.
Completion markers exist for base TGN, supervised XGBoost and rarity. Its
Isolation Forest output is absent, and the embedded stage audit remains stale;
the new read-only report will audit actual available predictions. Receipts:
`evidence/notebook-20261115/controls-s42-slice02/`.

Core seed-43 slice 01 returned **75**; snapshot SHA-256
`35337db3fdbe0cad12c2a4aabedb849c9ea2ab15fcf7cf92109aebe4c9ba276b`
and all **260 members** passed download checks. Its final online stage audit
verified **1/7 requested core methods**: attention-TGN AP **0.000366422457**,
recall **0.00**, **14,616** false alerts (**58,464/M negative-labeled**) at the
validation-selected 1,000/M threshold. GRU reached epoch 6 in the saved log and
retained its checkpoint. This unfavorable seed stays in the registered matrix.
All three frozen expert/head selection hashes are unchanged. Receipts:
`evidence/notebook-20261115/core-s43-slice01/`.

Controls slice 02 repeated **59 phase-2 tests** (15.04 s) and **13 archived-source
regressions** (1.08 s). Seed-43 slice 01 repeated the same suites (12.86 s and
0.97 s). Source/data identity remains the original input release 3.

The recovered lineages are now preserved as separate private Dataset packages:

- Controls: `supsen/latmove-flow-branches-20261121/4`, **READY**, package
  `artifacts/portable/flow-branches-v6/`; manifest SHA-256
  `5e508ea4dc79f86073dce866ce81daad020b53035cb1a7ee0ec8826c737a817a`.
- Seed 43: `supsen/latmove-flow-core-s43-snapshots-20261124/1`, initially provider
  **READY**, subsequently **rejected for pointer mismatch**, package
  `artifacts/portable/flow-core-s43-branches-v1/`; manifest SHA-256
  `432787c223bd6e58002b37d0e8371a73889ed09926b4df4f461653e8df9ce9a8`.

Both remote inventories contained the expected five flat files and matching archive
sizes. The seed-43 notebook's strict pointer check subsequently rejected that
Dataset, triggering the repair above. Dataset receipts:
`evidence/notebook-20261115/branch-dataset-v4.json` and
`core-s43-dataset-v1.json` in the same directory.

| Task | Kernel version | Package | Latest provider status |
|---|---|---|---|
| Controls slice 03 | `supsen/latmove-flow-controls-s42-slice03-20261124/1` | `artifacts/portable/flow-controls-s42-slice03-v1/` | COMPLETE |
| Core seed-43 slice 02, first attempt | `supsen/latmove-flow-core-s43-slice02-20261124/1` | `artifacts/portable/flow-core-s43-slice02-v1/` | ERROR before research |
| Controls slice-02 read-only report | `supsen/latmove-flow-report-controls-slice02-20261124/1` | `artifacts/portable/flow-report-controls-slice02-v1/` | COMPLETE |

Training retains the **180-minute controller / 11,100-second provider bounds**,
CPU-only single-threaded execution and two-task concurrency limit. The report
has a 30-minute verification envelope / 2,700-second provider limit. Seed-43 core
slice 02 checks the three frozen seed-42 selection hashes before execution.
The report reads the controls primary lineage directly: its newly exported
static controls have their own runtime metadata and must not be silently merged
over the earlier static branch's differing bytes.

At that earlier point, unique verified coverage was **11/55 focused, 8/35 core**.
The later base-TGN audit raised focused coverage to **12/55**; core stays **8/35**.
Seed 44 was subsequently submitted into the controls task's freed slot as recorded
above. Seeds 45–46 and five-seed uncertainty remain pending.

## Completed seed-42 core and earlier continuation — 24 November

Slice 03 finished successfully: research return code **0**, all **7/7 core runs**
audited, no pending run in its requested set. Its final snapshot SHA-256 is
`189567cbf4bb9748218ac55f7c7050354d6516c8d49bc469d15bd97696bfb968`.
All **206 members** passed download hash/size/inventory verification. Receipts:
`evidence/notebook-20261115/core-s42-slice03/`. The session repeated 59 phase-2
tests (10.98 s), 13 archived-source regressions (2.14 s), and the real checkpoint,
selection and serving checks before research. Total session work was about 101
minutes; the 180-minute bound was not reached.

| Newly completed seed-42 core method | AP | Recall at validation-selected 1,000/M | False alerts | FP/M negative-labeled |
|---|---:|---:|---:|---:|
| Hybrid without risk | 0.023300 | 0.32 | 327 | 1308 |
| Hybrid without path | 0.022923 | 0.32 | 335 | 1340 |
| Hybrid without sequence | 0.016255 | 0.26 | 566 | 2264 |

The four earlier core results and all three frozen selection hashes are unchanged.
The attention-TGN, GRU and hybrid selection hashes are in the slice-03
`evidence/selection-audit.json`. These are one-seed results. Five-seed uncertainty
and matched auth-only flow benefit remain pending.

Private branch Dataset **version 2 remains ready**, uploaded from
`artifacts/portable/flow-branches-v4/`. It contains this latest core snapshot and
the preserved static snapshot `6b31d56c…`; manifest SHA-256
`a96fef4f656f29ca848d6dbb223735f256f6ff431b0bf44a7bdcb27b648f8f21`.
The completed core merge and original controls task pinned input release 3 and
this exact branch version/hash:

- Combined audit: `artifacts/portable/flow-merge-report-s42-v6/`, kernel
  `supsen/latmove-flow-merge-core7-20261121/1`, 30-minute setup/verification envelope,
  2,700-second provider limit. **COMPLETE / passed**: audited ten focused runs
  and regenerated all 30 budget rows.
- Original controls slice: `artifacts/portable/flow-controls-s42-v1/`, kernel
  `supsen/latmove-flow-controls-s42-20261121/1`, seed 42, 180-minute envelope,
  11,100-second provider limit. Original archived runner and isolated mutable
  state. **Provider COMPLETE / research INTERRUPTED (75)**; saved base-TGN grid
  progress is detailed below.

The ten-run combined audit repeated **59 phase-2 tests** (11.95 s), **13
archived-source regressions** (1.05 s), and **four branch-integrity tests** (0.11 s).
Chronological event alignment, prediction/marker hashes, regenerated metrics,
validation-selected thresholds, expert fingerprints and exact mean arithmetic
passed. The final merged snapshot SHA-256 is
`6dd8d245e9b560d16cf45938cd67efc5e89b4245e8e2e4145157423291f27f55`;
all **262 members** passed download checks. Receipts:
`evidence/notebook-20261115/merged-core7-s42/`. All eight report files passed
hash verification in `evidence/notebook-20261115/flow-report-core7-s42/`.
The four original core metrics and three static-control metrics remain as in
the earlier table below; the three new ablations complete the ten-row report.

The original controls slice's downloaded snapshot SHA-256 is
`8276c5e3448ad38dd76340446fba90b6a62b60bb9ab732d948e35aa018a70543`.
All **228 members** passed verification. Receipts:
`evidence/notebook-20261115/controls-s42-slice01/`. The first **2/4 base-TGN grid
trials** completed; the third reached **epoch 6 per the saved log**. There are
**no final controls outputs**. Frozen attention-TGN, GRU and hybrid selection
hashes are unchanged; coverage remains **10/55 focused, 7/35 core, 30 operating
points**.

Manuscript build `supsen/latmove-paper-20261121/2` **COMPLETE / passed**, from
`artifacts/portable/paper-notebook-v4/`, embeds the verified ten-row report and all
three new ablations. Source/evidence checks, three XeLaTeX passes plus BibTeX,
PDF text gates and online rendering passed; all **five pages** were visually
checked and all **41 declared build artifacts** passed transfer verification.
Current PDF: `paper/phase2/main.pdf`, SHA-256
`90a3e9fccfa621bf6bf264339d5287948dd82c2ea023a186bac7c08c640d85aa`.
Evidence: `evidence/notebook-20261115/paper-core7-s42/`; preceding PDF preserved
in `paper/phase2/releases/previous-b7377ccf2bdd/`.

Private branch Dataset `/3` is **READY**, uploaded from
`artifacts/portable/flow-branches-v5/`, containing the verified controls snapshot
and preserved static snapshot. Its initial upload was interrupted; the retry
completed and the remote file inventory matches both archives. Manifest SHA-256:
`681af2101cb279170b9f610166034c064003f0fecbc2d53565fa3b7baccda30f`.
These earlier tasks pinned original input release 3 and this branch version:

- Controls slice 02: `supsen/latmove-flow-controls-s42-slice02-20261124/1`, package
  `artifacts/portable/flow-controls-s42-slice02-v1/`, **INTERRUPTED (124)**; 180-minute
  controller bound, 11,100-second provider limit.
- Controls merge/report: `supsen/latmove-flow-merge-controls-20261124/1`, package
  `artifacts/portable/flow-merge-controls-slice01-v1/`, **COMPLETE / passed**; read-only audit,
  30-minute controller gate and 2,700-second provider limit.
- Seed-43 core: `supsen/latmove-flow-core-s43-20261124/1`, package
  `artifacts/portable/flow-core-s43-v2/`, **INTERRUPTED (75)**; 180-minute controller bound
  and 11,100-second provider limit. Uses the original release `flow-20261115-v3`
  and explicitly pinned seed-42 expert/head selections.

The refreshed controls merge/report repeated **59 phase-2 tests** (14.50 s),
**13 archived-source regressions** (1.33 s) and **four branch-integrity tests**
(0.11 s), then passed the combined ten-run artifact/metric/threshold audit.
Final snapshot SHA-256:
`01bd42b3ea13f53e15a6c8abe9ff949bae8d462adbe31a58a1bea3508e7cd3fd`.
All **284 members** passed download hash, size, inventory and identity checks;
receipts are in `evidence/notebook-20261115/merged-controls-s42/`. All eight
report files passed hashes in `evidence/notebook-20261115/flow-report-controls-slice01/`.
This earlier report's coverage is **10/55 focused, 7/35 core, 30 operating points**.
The frozen selection hashes are preserved; its inventory predates the latest
base-TGN marker and seed-43 stage audit recorded above.

For that report's coverage, read `flow-report-controls-slice01/result-audit.json` or its
snapshot mirror `merged-controls-s42/evidence/reports/flow-20261115/result-audit.json`
under `evidence/notebook-20261115/`. The snapshot's top-level
`evidence/result-audit.json` is the preserved earlier seven-core-run stage audit.

The two training tasks own separate runtime copies and mutable caches, following
the revised plan's independent model/seed parallelism rule. Chronological streams
stay inside one state-owning task. Both remain CPU-only and single-threaded. This
continuation uses at most two concurrent training tasks; the report is a separate
verification task. After each finishes, retrieve its exact output and verify the
snapshot before resuming. The static/controls branch may contain different runtime
metadata, so never silently overwrite conflicting artifacts when joining lineages.

Frozen-selection generator checks **passed online** as
`supsen/latmove-selection-checks-20261124/1`: **38 tests passed** (0.19 s), fatal
lint and source/generated-notebook syntax passed. All ten declared artifacts
passed download hashes; receipts in `evidence/notebook-20261115/frozen-selection-checks/`.
`--frozen-selections` is now required when preparing core seeds 43–46. It pins
the three selection hashes and chosen configurations and checks the primary
snapshot's JSON before the controller can execute. The validation grid, archived
trainer and original input identity remain unchanged.

```powershell
uv tool run --with six --from kaggle==2.2.5 kaggle kernels status supsen/latmove-flow-core-s43-slice03-20261124/1
uv tool run --with six --from kaggle==2.2.5 kaggle kernels status supsen/latmove-flow-core-s44-slice02-20261124/1
uv tool run --with six --from kaggle==2.2.5 kaggle kernels status supsen/latmove-flow-report-s43-slice02-20261124/1
```

Next, retrieve seed-43 core slice 03 and seed-44 core slice 02 as each provider status becomes
**COMPLETE**. Download their small pointer/status receipts first, then only the
exact `.bin` named by each `latmove-output/latest.json`, using `--file-pattern`
and an adequate transfer timeout. Run `scripts/collect_portable_receipt.py` into
a new evidence directory before using a snapshot for the next private Dataset
version or continuation. Inspect the research return code and requested-run audit:
provider completion alone does not establish successful research completion.
Keep both task lineages and their frozen selections explicit when preparing the
next bounded slice; count only freshly audited final predictions.

A successful four-control stage will preserve all eleven seed-42 methods in one
snapshot: the seven restored core outputs and its own four control outputs. Use
that snapshot directly for the next report/resume. Its static-control exports
have their own invocation/runtime metadata, so retain their provenance and audit
them as that snapshot's outputs. The original static branch remains historical
evidence; the strict byte-conflict rule still applies to any later branch merge.

```powershell
uv tool run --with six --from kaggle==2.2.5 kaggle kernels status supsen/latmove-flow-controls-s42-20261121/1
uv tool run --with six --from kaggle==2.2.5 kaggle kernels status supsen/latmove-flow-merge-core7-20261121/1
```

## Earlier branch preservation and seed-42 continuation — 21 November

The static task completed with return 0 and three audited controls. Its snapshot
`6b31d56c6855d9020e4999a3ea7483b4272f82f9246518ae412db98f786f73a5`
and all 160 members passed download verification. Slice 02 completed at the
provider level but its research work was interrupted (return 124). Its snapshot
`59be7da48ca4662483b07e53b8e6f8f310ebaa1d403f4ceb33d3c9b605cbe6de`
and all 158 members passed byte verification. Small receipts are under
`evidence/notebook-20261115/flow-static-s42/` and `core-s42-slice02/`.

Slice 02 preserved a complete validation-only hybrid selection (hidden dimension
32, learning rate 0.001) plus mean/hybrid completion markers. Its old
`result-audit.json` still lists only the original two experts because the work
cutoff occurred before the stage-end audit. Use the fresh merged audit for final
coverage and metrics, not that stale count or the stale `running` stage receipt.

The earlier merge notebook `supsen/latmove-flow-merge-s42-20261115/1` failed before
model execution: requested `kernel_sources` were not mounted. The replacement
private Dataset is **version 1 ready** and contains five flat files, avoiding the
CLI's default directory-skip upload behavior. Its manifest SHA-256 is
`d231a411090257dfa4a14f22821654e2697008aafd2c32026d7803875f8b1f16`.
Both current notebooks pin that manifest, both snapshot hashes and input release 3.
The original input/source identities remain unchanged. Static caches and stale
neural results are excluded from the merge; conflicting static evidence is fatal.

Prepared task directories and current monitoring commands:

```powershell
uv tool run --with six --from kaggle==2.2.5 kaggle datasets status supsen/latmove-flow-branches-20261121
uv tool run --with six --from kaggle==2.2.5 kaggle kernels status supsen/latmove-flow-merge-s42-20261121/1
uv tool run --with six --from kaggle==2.2.5 kaggle kernels status supsen/latmove-flow-core-s42-slice03-20261121/1
```

- Dataset package: `artifacts/portable/flow-branches-v3/`.
- Submitted merge/report: `artifacts/portable/flow-merge-report-s42-v4/`, 2,700-second
  provider limit; repeats the original 59/13 gates plus four branch-integrity tests.
- Submitted core continuation: `artifacts/portable/flow-core-s42-slice03/`,
  original archived trainer and isolated mutable state, 180-minute bound.
- Hosted helper checks: `supsen/latmove-portable-branch-integrity-checks/1`
  **COMPLETE**; four tests passed (0.11 s), source/notebook syntax and fatal lint
  passed, all 18 declared files verified on download. Receipts:
  `evidence/notebook-20261115/branch-checks/`.

The fresh merge/report notebook **completed successfully**. It repeated **59
phase-2 tests** (13.82 s), **13 archived-source regressions** (1.20 s), the real
checkpoint/selection/serving checks, and **four branch-integrity tests** (0.11 s).
It audited all seven available final runs, identical event alignment, regenerated
metrics and thresholds, same-expert checkpoint fingerprints and exact float32
mean arithmetic. The overlapping test suites are separate executions.

| Seed-42 method | AP | Recall at validation-selected 1,000/M | False alerts | FP/M negative-labeled |
|---|---:|---:|---:|---:|
| Attention-TGN | 0.016255 | 0.26 | 566 | 2264 |
| GRU | 0.011733 | 0.12 | 284 | 1136 |
| Exact expert mean | 0.022882 | 0.28 | 268 | 1072 |
| Learned hybrid | 0.023353 | 0.32 | 328 | 1312 |
| XGBoost (supervised) | 0.631668 | 0.74 | 115 | 460 |
| Rarity | 0.000309 | 0.00 | 0 | 0 |
| Isolation Forest | 0.001504 | 0.00 | 55 | 220 |

The descriptive hybrid-minus-mean AP difference is **+0.000471623714**; recall
increases with additional false alerts. This is one seed on retrospective enriched
LANL, with five-seed uncertainty and matched auth-only flow benefit still pending.
At that earlier audit, the three ablations and base-TGN control were missing at
seed 42; slice 03 subsequently completed the three ablations as recorded above.

Report files (all eight declared files hash-verified):
`evidence/notebook-20261115/flow-report-merged-s42/`. Merged state and current test
receipts: `evidence/notebook-20261115/merged-s42/`. Final merged snapshot SHA-256:
`af945563a3e3e78cf85ac7754a8dd2f8ed91aa9c1128b65a8caf9d52cac60f34`.
The validation-only hybrid selection is frozen to hidden dimension 32 / learning
rate 0.001, selection SHA-256
`fc41c5b230724d7ca74b981a211a792d669939dd660bc6d0ea28aa5661645ec5`.
Hosted manuscript build `supsen/latmove-paper-20261121/1` **COMPLETE / passed**:
five pages, three XeLaTeX passes plus BibTeX, source/evidence checks and canonical,
flow-result and notebook timing text gates passed; all five online-rendered pages
visually checked. All **41 declared build artifacts** passed download verification.
That release's PDF SHA-256 is
`b7377ccf2bdd30c20413ee7ce4962a26fa634523f8014f8a2379dd38013b6eb7`.
Evidence: `evidence/notebook-20261115/paper-flow-s42/`; that PDF is now preserved in
`paper/phase2/releases/previous-b7377ccf2bdd/`, with its own preceding release in
`paper/phase2/releases/previous-808da06c9126/`. The editable flow table is generated
by the hosted audit and published alongside the manuscript sources.

The following records how the new packages were created; those destinations and
remote IDs already exist. Use fresh destinations and a new Dataset version for
future snapshots, then pin the matching package manifest:

```powershell
python scripts/package_flow_branches.py --core artifacts/portable/flow-core-slice02-output-v1 --static artifacts/portable/flow-static-output-v1 --output artifacts/portable/flow-branches-v3 --username supsen --dataset-id supsen/latmove-flow-branches-20261121 --version 1
python scripts/prepare_portable_notebook.py --release artifacts/portable/flow-20261115-v3 --output artifacts/portable/flow-merge-report-s42-v4 --kernel-id supsen/latmove-flow-merge-s42-20261121 --branch-dataset supsen/latmove-flow-branches-20261121/1 --branch-package artifacts/portable/flow-branches-v3 --job merge-report --seeds 42 --minutes 30
python scripts/prepare_portable_notebook.py --release artifacts/portable/flow-20261115-v3 --output artifacts/portable/flow-core-s42-slice03 --kernel-id supsen/latmove-flow-core-s42-slice03-20261121 --branch-dataset supsen/latmove-flow-branches-20261121/1 --branch-package artifacts/portable/flow-branches-v3 --job core --seeds 42 --minutes 180
```

Dataset creation ran from the package directory with `datasets create -p .` and
confirmed private visibility. Merge submission used `kernels push -p . -t 2700`
from its task directory; core submission used `kernels push -p . -t 11100`.

After the core slice finishes, retrieve its exact output, verify all snapshot
members, then audit its saved predictions and merge the independent static runs.
The base-TGN grid/control still needs continuation. Seeds 43–46 require the frozen
seed-42 expert/head selection hashes; no five-seed result is implied by this slice.

## Package and commands

The current release is `artifacts/portable/flow-20261115-v3/`.
Its `release-receipt.json` records input ZIP SHA-256, compressed/uncompressed size,
controller identity, ten optimizer checkpoints, nine exported experts and byte
readback status. `input-manifest.json` records every member hash. Original
temporary checkpoints remain intact.

```powershell
python scripts/package_portable_inputs.py --output artifacts/portable/flow-20261115-v3 --cache-root "C:\Users\nitro\AppData\Local\Temp\opencode\flow-check-inputs" --username supsen --dataset-version 3
uv tool run --with six --from kaggle==2.2.5 kaggle datasets status supsen/latmove-flow-inputs-20261115
uv tool run --with six --from kaggle==2.2.5 kaggle kernels status supsen/latmove-flow-verify-20261115
uv tool run --with six --from kaggle==2.2.5 kaggle kernels output supsen/latmove-flow-verify-20261115/3 -p artifacts/portable/flow-20261115-receipts-v3 --quiet
```

The package command records how this existing release was made; use a new
destination and incremented Dataset version for a revision. From the release's
**`dataset/` directory**, upload with:

```powershell
uv tool run --with six --from kaggle==2.2.5 kaggle datasets version -p . -m "Portable flow input revision" --quiet
```

For a first-ever new Dataset ID, use `datasets create -p . --quiet` instead.
From the release's **`kaggle/` directory**, submit with:

```powershell
uv tool run --with six --from kaggle==2.2.5 kaggle kernels push -p . -t 5700
```

Using `-p .` from those directories avoids an observed Windows CLI upload-cache
failure with slash-containing relative upload paths. The API rejected the
documented `copyright-authors` license ID; accepted metadata uses `other` and
preserves original dataset/code authorship and terms in its description.

Dataset creation is private by default; notebook metadata explicitly sets
`is_private: true`, GPU disabled, Internet enabled, Dataset version 3 attached.
Do not rerun create/push blindly: inspect existing dataset/version and kernel
status first. For a revised input package, create a new Dataset version, pin that
version in metadata and use its newly generated notebook checksum. A different
input identity needs a different snapshot store.

For Colab, upload the generated `colab/colab_flow_resume.ipynb` through File →
Upload notebook. Put `dataset/portable-flow-inputs.bin` in Drive under
`MyDrive/LatMove-Phase2/inputs/`. Authorize the mount and run the cells.
Default output: `MyDrive/LatMove-Phase2/snapshots/flow-v1/`.

### Historical recovery and first two core slices

The recovery notebook was prepared using the same release and saved verification
output, with a new private kernel ID and separate runtime state:

```powershell
python scripts/prepare_portable_notebook.py --release artifacts/portable/flow-20261115-v3 --output artifacts/portable/flow-restore-v3 --kernel-id supsen/latmove-flow-restore-20261115 --resume-kernel supsen/latmove-flow-verify-20261115/3 --job verify --seeds 42 --minutes 90
uv tool run --with six --from kaggle==2.2.5 kaggle kernels status supsen/latmove-flow-restore-20261115/1
```

This recovery task completed successfully. The generator then prepared
**`artifacts/portable/flow-core-s42/`** with `JOB='core'`, seed 42, and the recovery
output as its resume source. That first pilot was submitted from its directory
with the following command; its current successor is slice 03 above:

```powershell
uv tool run --with six --from kaggle==2.2.5 kaggle kernels push -p . -t 5700
```

The first pilot reached its bounded cutoff and saved complete expert outputs
and fusion-head progress. Its snapshot passed byte checks (111 members). The
read-only reporting notebook verified the two expert runs and generated six
operating-point rows. Slice 02 was submitted from those saved bytes:

```powershell
python scripts/prepare_portable_notebook.py --release artifacts/portable/flow-20261115-v3 --output artifacts/portable/flow-core-s42-slice02 --kernel-id supsen/latmove-flow-core-s42-slice02-20261115 --resume-kernel supsen/latmove-flow-core-s42-20261115/1 --job core --seeds 42 --minutes 180
uv tool run --with six --from kaggle==2.2.5 kaggle kernels status supsen/latmove-flow-core-s42-slice02-20261115/1
```

From that task folder, its submission used `kernels push -p . -t 11100`.
The recorded first slice reached its work cutoff in about 76 minutes, including
setup, before exporting; the next envelope is extended to the plan's three-hour
maximum because the archived fusion feature/replay stages were measured to be
long-running. Registered scientific selection and patience/epoch limits are unchanged.
For subsequent tasks use a new output directory/kernel ID and the latest
byte-verified snapshot in a versioned private branch Dataset. The current
`--branch-dataset`/`--branch-package` path above was introduced after the observed
missing notebook-output mounts. The unfinished base-TGN control follows the
current core slice; retain the already completed static predictions when merging.

Kaggle metadata may normalize attached source references to unversioned slugs.
The notebook's hard-coded input SHA-256 and snapshot identity checks remain the
acceptance boundary; `resume-request.json` records the actual attached pointer.
Preserve output versions rather than assuming a source slug is immutable.

## Gates, recovery and resource limits

The streaming pilot was prepared from the same private release:

```powershell
python scripts/prepare_portable_notebook.py --release artifacts/portable/flow-20261115-v3 --output artifacts/portable/stream-probe-v1 --kernel-id supsen/latmove-stream-probe-20261115 --job stream --seeds 42 --minutes 30
```

Its submission uses `kernels push -p . -t 2700` from that task directory. The
load subprocess has a 600-second process-group limit. The later full target uses
`--probe-seconds 1800`, kernel `supsen/latmove-stream-30min-20261115`, a 2,100-second
measurement process-group limit, and `kernels push -p . -t 3600`. Both passed.
Generated-load checks do not establish detection efficacy or new real-log integration.

1. Verify input ZIP and every member; preserve the original training ZIP hash
   `a9919dfea76cb37b78aff789e18b7f2aeaa351d4a8d7576c9f7d6d939f30d489`.
2. Extract into fast runtime disk; Kaggle `/kaggle/input` stays read-only. Kaggle
   scratch is `/tmp/latmove-session-*`; only `latmove-output/` is saved as output.
3. Require at least **10 GiB free runtime disk**. Bootstrap `uv==0.9.5` into a
   runtime-only folder and install managed **Python 3.12.3**, even when the host
   notebook uses Python 3.13. Create an isolated CPU environment; install explicit
   direct dependency pins plus historical transitive constraints and record all
   resolved packages with `pip freeze` and `pip check`.
4. The profile uses the historical November 6 dependency receipt as a starting
   point. Exact original flow-job environment parity is not assumed. A missing
   pinned version fails visibly; there is no unrecorded fallback to newest packages.
5. Run fatal-syntax/undefined-name lint, phase-2 tests, then the focused regression
   suite against the **archived research source** in a clean interpreter. Audit
   real checkpoint signatures, optimizer loading, cursors, exported fingerprints,
   protocol/scaling and saved validation selections. Reassemble the serving bundle.
6. Run `verify` first, then a fresh-session `verify` with `RESUME_POINTER` set to
   the preceding saved output's `latmove-output/latest.json`. Only then run `core`
   (seven methods, seed 42); later seeds require frozen seed-42 head selection.
   `controls` adds the four registered controls. A requested-stage completion is
   not completion of the full 35/55-run matrix.

**Limits:** default 90 minutes, setup/work deadline at +75 minutes, 15-minute
export reserve; controller accepts 30–180 minutes. Outer supervisor terminates
the full subprocess group at the envelope with a two-second kill grace. Kaggle
submission timeout is 5,700 seconds, allowing platform overhead. Initial slices
used one training task at a time; the current independent seed-42/43 tasks follow
the two-task limit documented above. CPU only, BLAS/OpenMP/Polars threads limited
to one. GPU promotion is pending
measured benefit/parity. RAM is recorded, not a fixed hard allocation guarantee.

Inputs and snapshots are ZIP-format archives with an opaque `.bin` extension;
Kaggle recursively expanded the original `.zip` upload, so its original byte
identity was unavailable to the first notebook. The successful version-3 input is
one intact **65,599,270-byte** archive. Do not rename it to `.zip` when
uploading it or publishing snapshots as a Dataset.

Snapshots use immutable archives with destination SHA-256 readback and a
commit-last pointer. A same-session restore is checked before tests. Exports
are attempted every 300 seconds and finally; retain at least two valid
generations. Recovery-point age depends on the trainer's own atomic saves and
actual transfer cost. Missing `expert.pt` after a completed optimizer save can
be reconstructed from those verified saved weights without refitting.

On Drive, the mounted destination is the persistence target. On Kaggle, runtime
output is **not durable until a notebook version/output is preserved**. Download
or attach the completed output to a fresh run and verify restoration. Sudden
provider termination can lose later work. If latest is corrupt, point explicitly
to the preceding `snapshot-*.bin.json`; do not accept partial ZIPs or mixed
completion markers. Read `session-status.json`, `receipts/*`, and snapshot
`evidence/result-audit.json`; return 75/124 means interrupted, not passed.

Published Colab limits are dynamic (free runtimes at most 12 hours, potentially
much shorter). Kaggle account RAM/disk/quota/lifetime must be checked in its UI;
no unverified weekly GPU-hour allowance is assumed. Incremental subscription
budget remains **USD 0**.

## Verified status

- CLI availability/help and authenticated Kaggle listing: **passed**; authenticated
  listing succeeded on **24 November 2026**.
- Input v3: **36 member hashes read back successfully locally and online**;
  65,599,270 bytes compressed, 85,526,043 bytes before outer compression. SHA-256
  `7ff3e790787144889eb1e8e291fed4ee525e24c04dfc4be9f0fdc7fb84300f08`.
- Private Dataset: https://www.kaggle.com/datasets/supsen/latmove-flow-inputs-20261115
  — **version 3 ready**, private input archive.
- Notebook: https://www.kaggle.com/code/supsen/latmove-flow-verify-20261115
  — **version 3 COMPLETE**, CPU verification only, 5,700-second provider timeout.
- Version 1: failed during input discovery because Kaggle expanded the ZIP;
  no tests/model execution reached. Log preserved at
  `artifacts/portable/flow-20261115-output-v1/latmove-flow-verify-20261115.log`.
- Version 2: managed setup, dependency checks and archive restore passed;
  **56 tests passed, 1 failed** because GRU lacks `parameter_fingerprint()`.
  Version 3 uses the existing shared `network_fingerprint()` in both auditor and test.
- Version 3: **59 phase-2 tests passed** (11.69 s); **13 archived-source regressions
  passed** (1.06 s), including interrupted/uninterrupted TGN, attention-TGN and
  GRU parity, exact-mean audit, corrupt snapshot rejection and missing-export repair.
  These are two suite executions with overlapping cases, not 72 unique tests.
- Managed Python **3.12.3**, PyTorch **2.15.0+cpu**, `pip check` and scoped fatal
  lint passed. Notebook host: Python 3.13.18, 4 reported logical CPUs and
  33,658,159,104 reported RAM bytes. Host filesystem free space is not a Kaggle
  saved-output quota. Full resolved dependency receipt is preserved.
- **All ten original optimizer checkpoints passed** signatures, optimizer load,
  cursors and fingerprints: nine complete, one base TGN interrupted at epoch 3,
  batch cursor 41,184, step 10,305. Both saved attention/GRU selections passed.
  No missing expert export needed reconstruction in these original inputs.
- Serving bundle reassembly/load passed; bundle hash
  `60fe71c2e3c3e1410f52fe4ebe9acdd396f17b707fc1752a43f42ff88a5f6a82`.
  This is a load/identity check, not new held-out inference evidence.
- Final saved snapshot SHA-256:
  `13225dc52a3c1e5046c4ba7febc7c3bf96d3c3a68a9f7ce5a287acfbd9bd0018`.
  Its download and **all 48 members** passed transfer hash checks. Small online
  receipts are mirrored under `evidence/notebook-20261115/verification/`;
  `transfer-receipt.json` records their hashes. The session reached its successful
  work status in 457.78 s; whole notebook output conversion finished around 483 s.
- Fresh-runtime saved-output recovery:
  https://www.kaggle.com/code/supsen/latmove-flow-restore-20261115 — **version 1 COMPLETE**.
  `resume-request.json` confirms the exact `13225dc5…` source snapshot. Repeated
  gates: **59 phase-2 tests passed** (11.05 s), **13 archived-source tests passed**
  (1.15 s), original checkpoint/selection audit and serving load passed. Work status
  completed after 445.37 s. New snapshot SHA-256
  `8244585fd3fd04ec09186ad15167c7062aef42e6a4e442887df5bd550bf7aa56`;
  downloaded archive and all **67 members** passed byte verification. Mirrored
  receipts: `evidence/notebook-20261115/recovery/`.
- Colab notebook is packaged; Drive mount/runtime verification is **not performed**.
- Final seed-42 flow exports: **7/7 core and 4/4 controls audited**. The complete
  eleven-run report preserves all **33 operating-point rows** in
  `evidence/notebook-20261115/flow-report-seed42-complete/operating-points.csv`;
  all seven declared report files passed hashes. The complete controls snapshot
  and all **306 members** passed transfer checks. Unique coverage including the
  separately audited seed-43 attention-TGN is **12/55 focused, 8/35 core**.
  Preceding ten-run reports are preserved in `flow-report-controls-slice01/`,
  `flow-report-controls-slice02/` and `flow-report-core7-s42/` under the evidence directory.
  The earlier seven-run report retains its 21 rows in
  `evidence/notebook-20261115/flow-report-merged-s42/operating-points.csv`.
  Controls slice 01 adds saved grid progress, without final control outputs.
  These are one-seed descriptive results; five-seed uncertainty remains pending.
- Slice 01 snapshot SHA-256
  `622dc0dc0b6c76305a3e8d5a945404f775fa6c2bd250f29ae6063a4130418f90`
  and all 111 members passed download checks. Receipt location:
  `evidence/notebook-20261115/core-s42-slice01/`.
- Full notebook streaming acceptance passed: 18,000/18,000 scored, 17,000
  post-warm-up latency measurements, p95 scoring 1.2775 ms, p95 receive-to-SSE
  2,991.0836 ms, maximum delivery 5,991.622 ms, zero restart score error,
  zero final backlog, all nine gates passed. Eight artifact hashes verified;
  `evidence/notebook-20261115/stream-30min/` contains measured receipts.
- Saved generated-load viewer version 3 completed:
  https://www.kaggle.com/code/supsen/latmove-stream-viewer-20261115
  — displays twelve hash-verified decisions from the full 30-minute output.
  HTML SHA-256 `c5d7a1663a71dd0bea6825df76987fbedff2e6c6e0ad8f1bbb86f70847ddeb0d`;
  receipt and HTML are in `evidence/notebook-20261115/viewer/`.
- Earlier staged manuscript notebook build:
  https://www.kaggle.com/code/supsen/latmove-paper-20261115 — **version 2 COMPLETE**.
  It records separate historical and Kaggle measurements plus the two verified
  seed-42 expert results; full flow comparison and real held-out efficacy remain disclosed.
  Source/evidence checks, three XeLaTeX passes plus BibTeX, PDF text gates and
  online page rendering passed. All four rendered pages were visually checked;
  the PDF and 36 build artifacts passed download hash verification.
  That four-page PDF SHA-256:
  `808da06c9126d653c0939a4c302e4d5603e8921aa906b256be584ede17a906bd`.
  It is preserved in `paper/phase2/releases/previous-808da06c9126/`; the current
  five-page release above adds the combined verified flow pilot. The older
  three-page PDF remains in `paper/phase2/releases/previous-008b4bdf5520/`.
- Independent static control task **completed**:
  `supsen/latmove-flow-static-s42-20261115/1` ran rarity, Isolation Forest and
  supervised XGBoost from the archived source on the exact prepared flow splits.
  It deliberately skips the incomplete base-TGN grid, has a separate mutable
  runtime snapshot, a 900-second computation limit plus export, and a 2,700-second
  provider limit. All three requested runs passed its online artifact/metric audit;
  its final snapshot and 160 members passed download hashes. XGBoost keeps its
  distinct supervised interpretation.
- The one-seed flow pilot is verified; five-seed confirmation and a flow/hybrid
  superiority claim remain unestablished.

### Download and inspect future output

From the project root, download the saved output version and copy its small
receipts after byte verification (these commands perform file transfer/hashing):

```powershell
uv tool run --with six --from kaggle==2.2.5 kaggle kernels output supsen/latmove-flow-restore-20261115/1 -p artifacts/portable/flow-restore-receipts-v1 --quiet
python scripts/collect_portable_receipt.py --download artifacts/portable/flow-restore-receipts-v1 --output docs/phase2/evidence/notebook-20261115/recovery
```

The destinations above already exist for this successful recovery; choose new
destinations for future versions. Large downloads may need a longer CLI timeout
in the calling harness. To inspect a failure quickly, download only receipts with
`--file-pattern ".*\.(json|log|xml|txt)$"`, then fetch the exact `.bin` named by
`latmove-output/latest.json` before running the collector. The collector rejects
missing/corrupt archive bytes and never deserializes model weights locally.

## Documentation checked

- https://github.com/Kaggle/kaggle-cli/blob/main/docs/README.md
- https://github.com/Kaggle/kaggle-cli/blob/main/docs/kernels.md
- https://github.com/Kaggle/kaggle-cli/blob/main/docs/datasets.md
- https://research.google.com/colaboratory/faq.html
- https://pypi.org/project/colab-cli/
- https://docs.cloud.google.com/colab/docs/schedule-notebook-run

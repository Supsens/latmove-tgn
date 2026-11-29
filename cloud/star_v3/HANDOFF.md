# AWS handoff — current overnight run, 6–7 November 2026

**Read this current section first. The morning handoff below is retained as historical context and does not describe the active worker.** The user asked to finish tonight's software/documents by 23:00 IST, leave AWS training overnight, and shut down the laptop normally after saving. Closing Codex or shutting down the laptop does not stop AWS. Check back at **08:00 IST on 7 November**; the full matrix may require another bounded run.

## Current worker and processes

- Instance `i-0a06679a23c9a89b1`, `us-east-1`, `c7i.2xlarge` (8 vCPUs, 16 GiB RAM), launched 21:37:48 IST on 6 November.
- Hard termination no later than **7 November 07:38:06 IST / 02:08:06 UTC**. Normal queue deadlines can terminate the worker earlier, around 07:25–07:28 IST. Runtime deadlines allow checkpointing before the independent hard timer.
- Launch price USD 0.357/hour; ten-hour compute ceiling approximately USD 3.57, plus storage/network charges. Encrypted 60 GiB gp3 root volume is deleted at termination. Project cap remains USD 100 allocated 70/10/20; no automatic new instances.
- Main queue: cloud-init process `/opt/star-v3/queue_worker.py`. There is **no** `star-worker.service`; check the process and job status instead.
- Synthetic: `star-synthetic.service`, source `/opt/star-v3/synthetic-source`, saved job `background-jobs/004-synthetic-night.json`.
- Analysis: `star-analysis-v9.service`, source `/opt/star-v3/analysis-source-v9`; regenerates available completed predictions and paired comparisons on the cloud worker. It replaced the older analysis service while idle and did not restart training.
- All durable evidence is under `s3://mlcha-2026-908768512420/latmove/star-v3-20261106/`. Local laptop shutdown is independent of these processes.

## Current evidence and outstanding work

Authentication and flow preparation completed. The audit passed with train/validation/test positives **598/52/50**, selected counts **100,598/100,052/250,050**. Keep the enriched-sampling, contaminated-training and previously-examined-LANL disclosures.

At 22:32 IST, 381 synthetic run markers and six authentication run markers were present. The verified v9 analysis snapshot contains 387 runs and 56 full five-seed paired comparisons, with 47 incomplete pairs. These are snapshots taken while new runs finish. First-background hybrid AP is 0.2393, mean fusion 0.2365, and TGN 0.2623. All four hybrid-minus-mean paired intervals include zero. Do not claim STAR is best or its gain is established.

Final cloud verification receipts: deployment `23f3ef71-eaec-4486-9862-bd232d2ba976`, follow-up `3f7f83b1-3b6e-40b3-bb5a-8a4e51cd69f1`, both succeeded. Bundle v9 SHA-256 is `179874a4954c175435824550a39bbc70a44927925afd5c31eed12bb51d5dea7b`. This bundle changes analysis only: narrow column reads, atomic output files and bounded subprocess execution. Training retains its previously loaded source and configuration. Both training processes and `star-analysis-v9` were active; 43 GiB disk space remained. The latest LANL head checkpoint was confirmed durable in S3 at 22:32:58 IST.

Measured environment details and verification summary are in `cloud/star_v3/environment_snapshot/`; originals are in S3 `results/009-environment/`. The analysis deadline precedes worker shutdown, so the last few new training runs can need regeneration in the next session.

The official reference numerical issue was repaired by committing the already projected memory tensor, preserving the upstream assertion. Source v7 contains that separate adapter correction; vendored official code remains pinned and unchanged. Prior official-reference artifacts are provisional until the final provenance is reconciled. Do not erase or relabel historical results.

The repaired night-training source bundle is `bundles/v7.zip`, SHA-256 `8228075b2d0a851ac159fe10382b5c7a6b784665c8aedb015eb3c1cf8b444aed`. The latest analysis bundle is `bundles/v9.zip` as recorded above. Do not treat an analysis-only bundle update as a retraining event or retroactively change the provenance of completed predictions.

The local API/dashboard, causal-flow implementation, comparison controls, resume support and analysis code are implemented. Local focused checks passed 22 tests, frontend 21 tests, and current cloud verification 22 passed/one Windows guard skipped. Report/slides are finished; the paper is a partial-results draft. Full LANL/flow, second-background and final analysis completion remain outstanding.

## Morning inspection commands

Run these read-only commands from the project folder in PowerShell, using the existing AWS CLI authentication:

```powershell
aws ec2 describe-instances --region us-east-1 --instance-ids i-0a06679a23c9a89b1 --query 'Reservations[].Instances[].{Id:InstanceId,State:State.Name,Launched:LaunchTime}' --output table
aws s3 cp s3://mlcha-2026-908768512420/latmove/star-v3-20261106/results/004-synthetic/status.json - --region us-east-1
aws s3 cp s3://mlcha-2026-908768512420/latmove/star-v3-20261106/results/006-train-auth/status.json - --region us-east-1
aws s3 cp s3://mlcha-2026-908768512420/latmove/star-v3-20261106/results/007-train-flow/status.json - --region us-east-1
aws s3 cp s3://mlcha-2026-908768512420/latmove/star-v3-20261106/results/008-analysis/status.json - --region us-east-1
aws s3 cp s3://mlcha-2026-908768512420/latmove/star-v3-20261106/results/008-analysis/analysis_manifest.json - --region us-east-1
```

A missing later-job status means it may not have started. `completed-snapshot` means analysis of the then-available artifacts, not the entire experiment matrix. `interrupted` is a resumable runtime stop; `failed` requires traceback inspection before restart. Read the relevant `job.log` and saved checkpoint metadata. Do not restart a failed job blindly.

To refresh the local dashboard without downloading large checkpoints, mirror only public run evidence:

```powershell
aws s3 sync s3://mlcha-2026-908768512420/latmove/star-v3-20261106/results/ artifacts/star-v3/ --region us-east-1 --exclude '*' --include '*/runs/*/complete.json' --include '*/runs/*/manifest.json' --include '*/runs/*/scores.parquet' --include '*/runs/*/validation_scores.parquet' --include '*/runs/*/event_metrics.json' --include '*/runs/*/paths.json' --include '*/runs/*/path_metrics.json' --only-show-errors
.\start_hybrid.ps1
```

Open `http://127.0.0.1:3013/hybrid`. The standalone v3 API is on 8013. Historical legacy artifacts currently fail their older integrity manifest; preserve them instead of rehashing them silently. The v3 service reads only completed, verified public evidence.

For a new worker, first check actual remaining credits/billing, quota, current price and remaining project budget. Use the durable S3 results and saved job definitions with a new bounded instance and `bootstrap_night.sh` (or a deliberately reduced runtime). Restore checkpoints before training. The queue's required-files policy redownloads missing public raw inputs. Resume the synthetic job separately using the saved night definition and its exact source bundle. Keep training data/config signatures fixed; changed inputs require new output/cache locations. Do not provision a replacement automatically from these instructions.

## Tonight's shutdown handoff

Save the release package and paper sources, complete visual checks, record the final cloud status, and pause heartbeat `finish-star-tgn-overnight` before a normal local shutdown. Do not force applications closed. If unsaved work prevents shutdown, leave the computer on and report the actual blocker. AWS checkpoints and the hard timer continue independently. The final measured manuscript still waits for completed experiments.

---

## Historical morning handoff — superseded

The worker and the synthetic experiment service run on AWS independently of the
Codex window and laptop. Closing the app or shutting down the laptop does not
stop them. Return around **17:00 IST on 6 November** to inspect progress and
resume unfinished runs. This is not a promise that the full matrix will finish
by that time.

## Worker and limits

- Instance: `i-0b1e9ffd5fb22c555`, region `us-east-1`.
- Type: `c7i.2xlarge`, 8 vCPUs, 16 GiB RAM; GPU quotas are currently zero.
- Launch: 10:33:36 IST. Bootstrap installs a six-hour hard termination timer,
  confirmed for **16:33:52 IST** by systemd. Training deadlines allow checkpointing before it.
- Quoted compute: USD 0.357/hour; first worker at most USD 2.142 compute,
  plus the encrypted 40 GiB gp3 disk, public IPv4 and S3 request/storage charges.
- Instance-initiated shutdown is configured to **terminate**; root disk is
  deleted. S3 artifacts persist. Project allocation remains USD 70 compute,
  USD 10 storage/transfer and USD 20 reserve; no automatic replacement instances.
- S3: `s3://mlcha-2026-908768512420/latmove/star-v3-20261106/`.
- Logs and checkpoints synchronize about once per minute. A sudden interruption
  can lose work since the most recent durable checkpoint, not the entire run.

## Jobs

| Job | Purpose |
|---|---|
| 001-verification | Completed initial cloud optimizer and checkpoint tests |
| 002-public-inputs | Completed public LANL downloads, with SHA-256 receipts |
| 002b-verification-red | Expected development failure before adding static trainer; preserved audit |
| 002c/002d/002e-verification | Completed expanded cloud verification: 20 passed, 1 skipped; 002d and 002e include official TGN |
| 003-prepare-auth | Full chronological LANL scan, deterministic sampling and positive-coverage audit |
| 004-synthetic | Independent `star-synthetic.service`: new AuthChain datasets, primary experts/hybrid first, then full comparison matrix |
| 005-prepare-flow | Causal completed-flow context after authentication preparation |
| 006-train-auth | Authentication comparisons, hybrid, matching-expert mean and ablations |
| 007-train-flow | Corresponding comparisons with completed-flow context |

The main queue is a separate process started by cloud-init. The synthetic job
was launched with SSM/systemd and is intentionally outside the main queue so it
can train while LANL is scanned. The main queue remains unsealed until handoff
work is fully reconciled; the hard timer always bounds the worker's lifetime.

Grid: hidden dimensions 32/64 and learning rates 0.001/0.003; at most 20 epochs,
patience three; final seeds 42–46. The first synthetic pass uses seed 42 to
produce a complete primary comparison sooner, then the job resumes the full
matrix. Those initial single-seed outputs are preliminary.

Validation and test must each have at least 20 uniquely matched LANL positives.
If the coverage audit fails, dependent LANL jobs remain blocked. Do not silently
relax the requirement or tune windows using results. Synthetic experiments are
reported separately.

## Inspection and recovery

Read S3 `results/<job>/status.json` and `job.log`. Completed runs contain
`complete.json`, prediction Parquet files, validation scores, component evidence,
selected threshold, paths, metrics and checkpoints. Model selection uses
validation labels; training labels are removed from self-supervised objectives.

For a replacement worker, recheck price, credit balance, quota and remaining
project budget. Reuse `bootstrap.sh` and the durable S3 prefix with another
bounded instance; the queue restores results. The download job lists required
raw paths, so a fresh instance re-downloads missing public raw files. Resume the
synthetic service separately after restoration using its saved job definition
under `background-jobs/004-synthetic.json` and the same v4 source bundle.
Never blindly restart a job marked failed; inspect its traceback first.

Training checkpoints include optimizer, epoch/batch progress, temporal state,
random state and validation-selected weights. Shared expert caches allow exact
checkpoint controls and avoid unnecessary refitting. Keep data/configuration and
source versions unchanged when resuming; changed inputs must get new output and
cache locations.

## Deliverables and remaining work

Submission DOCX, PDF and 11-slide PPTX are complete in `submission/`; original
templates remain untouched. The report is 33 pages and has 15 primary references.
Declarations/signatures/designations that were not confirmed remain unfilled.

The versioned hybrid, selective risk, causal flow join, baseline/reference
adapters and cloud runners are implemented. The full experiment matrix is not
complete. Paired/scenario uncertainty reporting, full API/dashboard evidence
integration, the final whole-change independent review, and the measured IEEE
manuscript/PDF remain. The report does not assign invented performance to the
hybrid. Preserve the previous manuscript and historical results.

Official TGN source is pinned at
`d55bbe678acabb9fc3879c408fd1f2e15919667c` with its license. Its adapter uses the
host roster for zero-feature memory allocation and strict-past neighbor queries.
Static GraphSAGE and rarity are feature-blind structural controls; disclose that
they do not consume flow attributes. Authentication-only hybrid results are the
no-flow control for the flow-augmented experiment; match seeds and partitions.

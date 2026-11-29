# STAR-TGN continuation handoff

> **Historical handoff.** The active plan is now
> [Kaggle/Colab only](../../phase2_online_only_plan_2026-11-15.md), effective
> 15 November 2026. AWS recovery/launch steps below are no longer the execution
> path. Read `docs/phase2/progress.md` and its runtime amendment before continuing.

Portable brief for any model or engineer continuing the STAR-TGN Phase-I project.
The original Astra conversation is not stored in this repository; this document
reconstructs the approved plan and current state from the saved ledger, cloud
handoff, review brief, S3 artifacts, and git working tree.

Verified 7 November 2026, 08:36-08:52 IST. Recheck all live AWS values before
spending money; this file is a snapshot, not a live monitor.

## 1. Mission and approved plan

The project is a Phase-I major project: STAR-TGN, a hybrid lateral-movement
detector combining a temporal graph/attention expert with a per-source GRU
expert, learned convex fusion, selective risk, causal completed-flow context,
and path explanations. The approved 6 November plan has five workstreams:

1. Implement the versioned STAR-TGN v3 stack without changing legacy models:
   frozen graph and sequence experts, exact-average control, learned fusion,
   risk gating, causal completed flows, baselines and ablations, resumable
   checkpoints, official TGN adapter, cloud runners.
2. Run the cloud matrix on AWS: synthetic AuthChain, LANL authentication, and
   LANL completed-flow datasets.
3. Regenerate metrics, paired uncertainty, and path results from completed
   predictions in a cloud-only analysis job.
4. Serve saved evidence through the standalone v3 API and `/hybrid` dashboard.
5. Deliver the 33-page Phase-I report, 11-slide external-review deck, an honest
   IEEE-style paper draft with supplement, and a verified release package.

Non-negotiable constraints from the approved plan:

- No training or experiment preprocessing on the Windows laptop. Training,
  preprocessing, and analysis regeneration run only on approved Linux cloud
  runtimes (`src/latmove_tgn/training/cloud_guard.py:6`).
- Preserve legacy models, historical results, and pre-existing uncommitted
  changes. Never relabel legacy numbers as STAR-TGN results.
- Do not invent ranks or performance. Report null and inconclusive outcomes.
- Keep unconfirmed signatures, designations, certifications, and contribution
  declarations blank for the team to complete.
- AWS project cap is USD 100: USD 70 compute, USD 10 storage/transfer, USD 20
  reserve. Do not launch replacement instances automatically.

## 2. Authoritative files

Read these before making changes:

| File | Purpose |
|---|---|
| `docs/implementation/STAR_TGN_PROGRESS.md` | Implementation ledger, rulings, completed work, measured evidence. |
| `cloud/star_v3/HANDOFF.md` | AWS worker history, inspection commands, recovery rules. |
| `submission/START_HERE.md` | Delivery entry point and document status. |
| `.build/review-night.md` | Requirements and the final whole-change review scope. |
| `paper/star_tgn_hybrid_v3/README.md` | Paper status and build instructions. |
| `src/latmove_tgn/training/cloud_guard.py` | Hard no-laptop-training boundary. |
| `cloud/star_v3/run_matrix.py` | Experiment matrix and resume logic. |
| `cloud/star_v3/queue_worker.py` | Bounded S3-backed job queue. |
| `cloud/star_v3/bootstrap_night.sh` | Night worker bootstrap and 10-hour timer. |

The August 2026 foundation plan under `docs/superpowers/plans/` describes the
original 14-task TGNN prototype. That base work is already implemented and
committed; the November work in the untracked files is the current extension.

## 3. Verified state on 7 November 2026

### AWS

- Worker `i-0a06679a23c9a89b1` (`c7i.2xlarge`, `us-east-1`) terminated under its
  bound. No EC2 instances are running.
- Durable evidence is in `s3://mlcha-2026-908768512420/latmove/star-v3-20261106/`.
- Free Tier API reported **USD 118.53** remaining credits at the time of this
  handoff. Recheck before launching.
- GPU quotas were zero at the previous launch; the matrix runs on CPU. Recheck
  quotas and current on-demand price instead of assuming the old quote.
- Last quoted compute price was USD 0.357/hour. A full 10-hour session is about
  USD 3.57 plus storage, public IPv4, and S3 request charges.

### Experiment status

| Job | State | Evidence |
|---|---|---|
| `003-prepare-auth` | Completed | LANL authentication dataset, audit passed 598/52/50 positives. |
| `004-synthetic` | Completed | **600/600 runs**: 8 background/technique settings x 15 methods x 5 seeds. |
| `005-prepare-flow` | Completed | LANL completed-flow dataset and manifest. |
| `006-train-auth` | **Interrupted** at 07:25 IST | **48/75 runs** saved; return code -15 was the queue deadline, not a crash. |
| `007-train-flow` | **Never started** | 0/75 runs; no status file. |
| `008-analysis` | Completed snapshot | 646 runs, 112 paired comparisons, 9 pending pairs. |

Missing `006` runs, 27 total:

- `tgn`, `star_tgn`, `star_tgn_v2`, `graphsage`, `official_tgn` x 5 seeds = 25
- `star_tgn_hybrid_no_path` seed 46 and `star_tgn_hybrid_no_sequence` seed 46 = 2

`007` is missing the full 75-run matrix: 10 primary models plus 5 hybrid
variants across seeds 42-46.

### Expected final totals

- Completed runs: **750** = 600 synthetic + 75 authentication + 75 flow.
- Paired comparisons: **141** = 10 datasets x 14 comparators, plus the
  hybrid authentication-only versus completed-flow cross-view comparison.
- Pending pairs: **0**.

If the provisional official-TGN runs are rerun into a separate prefix, the
analysis replaces them by `(dataset_hash, model, seed)`, so the final run count
remains 750; the repaired prefix must still be passed to final analysis.

### Documents and code

- Phase-I report (33 pages) and 11-slide deck are complete in `submission/`.
- Paper and supplement are a **partial-results draft** only.
- Local implementation is complete enough for continuation; focused local
  checks previously passed 22 Python tests, 21 frontend tests, and 22 cloud
  tests with one Windows-only skip.
- The v3 API/dashboard reads verified saved evidence only; it does not train.

### Scientific evidence and caveats

- First new synthetic background: hybrid mean AP 0.2393, exact-expert mean
  0.2365, TGN 0.2623. All four paired hybrid-minus-mean intervals include zero.
  Do not claim STAR superiority.
- LANL authentication is incomplete. Partial numbers (for example supervised
  XGBoost AP around 0.632) are descriptive and must not become final claims
  until the matrix and final analysis complete.
- The `background-20261106-*` `official_tgn` runs (20 runs, 4 settings x 5
  seeds) lack the fixed `numerical_commit` marker in their manifests. Treat
  them as provisional. The `background-20261107-*` runs contain the fix.
- `008-analysis` was generated before the final seed-46 files landed; its 9
  pending LANL pairs are a snapshot artifact, not a permanent failure.

### Git state

- Branch: `cursor/live-metrics-gpu-training`.
- The STAR-TGN work is almost entirely uncommitted or untracked. Do **not**
  reset, clean, stash, or checkout another branch. The working tree is the
  primary source copy; S3 holds source bundles `v7.zip` (training) and
  `v9.zip` (analysis).
- A safety commit or full backup is recommended before significant edits. Do
  not commit unless the user asks.
- Snapshot copies of touched files exist under `.build/before-hybrid` and
  `.build/before-night`.

## 4. Remaining work in order

1. Preserve the working tree and record its state.
2. Resume AWS training until `006` and `007` both complete.
3. Regenerate final analysis from all completed predictions.
4. Reconcile the provisional official-TGN runs.
5. Update the paper, report/slides where needed, and release package from
   measured evidence.
6. Run final review, tests, dashboard verification, and archive.

## 5. Resume AWS training

### Launch mechanics

Use the prior launch definition `.build/launch-star-night.json` as the template.
It specifies:

- AMI `ami-0d6dd9e8265d48906` as recorded in that file, `c7i.2xlarge`, `us-east-1`
- subnet `subnet-0ad30dcca5c03e022`
- security group `sg-0db273e882e845400`
- instance profile `latmove-worker`
- 60 GiB encrypted gp3 root, delete on termination
- instance-initiated shutdown behavior `terminate`
- IMDSv2 required
- user data containing `cloud/star_v3/bootstrap_night.sh`

Before launching:

```powershell
aws sts get-caller-identity --region us-east-1
aws freetier get-account-plan-state --region us-east-1
aws ec2 describe-instances --region us-east-1 --filters "Name=instance-state-name,Values=pending,running,stopping,stopped" --query 'Reservations[].Instances[].{Id:InstanceId,State:State.Name,Type:InstanceType,Launched:LaunchTime}' --output table
```

Launch a fresh bounded instance with a **new** `ClientToken` (for example
`star-v3-20261107-worker3-night`). Keep the same S3 prefix. Do not change dataset
configurations, source bundle, seeds, or time windows.

After boot, the user data:

1. installs the Python environment,
2. syncs durable results from S3,
3. starts the main queue with a 9-hour-50-minute runtime and a 10-hour hard
   shutdown timer,
4. downloads and runs jobs from `s3://.../jobs/`.

### What the queue will do

`queue_worker.py` skips completed jobs whose required files exist, skips failed
jobs, and retries interrupted jobs after syncing results. On the next session it
will therefore:

- skip completed queue jobs `003`, `004`, `005`,
- rerun `006-train-auth`, resuming existing run checkpoints,
- then start `007-train-flow`,
- likely interrupt `007` at the deadline; the following session resumes it.

`008-analysis` is not in `jobs/`; it is managed by the separate analysis
service described below.

Check the queue with:

```powershell
aws ec2 describe-instances --region us-east-1 --instance-ids <INSTANCE_ID> --query 'Reservations[].Instances[].{Id:InstanceId,State:State.Name,Launched:LaunchTime}' --output table
aws s3 cp s3://mlcha-2026-908768512420/latmove/star-v3-20261106/results/006-train-auth/status.json - --region us-east-1
aws s3 cp s3://mlcha-2026-908768512420/latmove/star-v3-20261106/results/007-train-flow/status.json - --region us-east-1
aws s3 cp s3://mlcha-2026-908768512420/latmove/star-v3-20261106/results/008-analysis/status.json - --region us-east-1
```

Inspect `job.log` after any `failed` status before restarting. Do not blindly
relaunch a failed job.

### Analysis service

The queue does not run `008-analysis`. Start the v9 analysis monitor separately
via SSM, following the command set saved in `.build/ssm-analysis-v9.json`:
download `bundles/v9.zip`, verify its SHA-256
`179874a4954c175435824550a39bbc70a44927925afd5c31eed12bb51d5dea7b`, and run
`cloud/star_v3/analysis_monitor.py` from `/opt/star-v3/analysis-source-v9`.
The monitor regenerates completed predictions while training continues and
writes snapshots to `results/008-analysis/`.

### Session and cost estimate

The first night produced 48 authentication runs plus hyperparameter selection in
about 9.5 hours. The missing authentication group is cheaper than the GRU and
attention models that dominated the first night, but the flow matrix is a full
75-run job. Budget **3-4 more bounded sessions** and roughly **USD 11-15 compute**
at the old price, plus storage. Verify progress after the first session and
recompute. Do not exceed the USD 100 project cap.

## 6. Final analysis

After `006` and `007` are `completed` with 75 runs each, run on the cloud worker:

```bash
export STAR_TGN_CLOUD=1
export PYTHONPATH=/opt/star-v3/analysis-source-v9/src
/opt/star-venv/bin/python cloud/star_v3/regenerate_research.py \
  /opt/star-v3/results/004-synthetic \
  /opt/star-v3/results/006-train-auth \
  /opt/star-v3/results/007-train-flow \
  --output /opt/star-v3/results/008-analysis
/opt/star-venv/bin/aws s3 sync /opt/star-v3/results/008-analysis \
  s3://mlcha-2026-908768512420/latmove/star-v3-20261106/results/008-analysis/ \
  --exclude '*.tmp' --only-show-errors
```

If an official-TGN repair prefix exists, pass it **after**
`/opt/star-v3/results/004-synthetic` so fixed runs replace provisional ones in
the analysis keyed by dataset, model, and seed. Then verify:

- `run_count` is 750 (the repaired prefix deduplicates by dataset, model, seed),
- `paired_comparisons` is 141,
- `incomplete_pairs` and `pending_pairs.json` are empty,
- `prediction_hashes_checked` and `metrics_regenerated` are true.

Copy the final `008-analysis` evidence to
`paper/star_tgn_hybrid_v3/evidence/`, and mirror public run evidence locally for
the dashboard as described in `cloud/star_v3/HANDOFF.md`.

## 7. Official-TGN provenance repair (recommended)

Preserve the old 20 provisional runs. Rerun only `official_tgn` into a new output
prefix using the v7 training bundle or an equivalent fixed source. Add
`jobs/010-official-fix.json` with this complete job definition:

```json
{
  "id": "010-official-fix",
  "bundle": "latmove/star-v3-20261106/bundles/v7.zip",
  "dependencies": ["004-synthetic"],
  "commands": [
    ["PYTHON", "cloud/star_v3/run_matrix.py", "/opt/star-v3/results/004-synthetic/authchain", "--models", "official_tgn"]
  ]
}
```

Passing the `authchain` root preserves the original output names
(`background-20261106-DCOM`, and so on). The command reruns both nights for
consistency: 8 datasets x (4 selection fits + 5 seed runs). This is cheap for
the synthetic data and avoids a naming mismatch in the final comparison table.
The queue sets `STAR_RESULTS` to `results/010-official-fix`, so the repaired runs
land under a separate prefix and do not overwrite history. Pass
`/opt/star-v3/results/010-official-fix` to final analysis after the `004` root.

Alternatively, exclude the first-night official-TGN rows and state that
limitation in the paper. Do not silently delete or relabel the provisional
artifacts.

## 8. Paper, report, and delivery finalization

After final analysis:

1. Update `paper/star_tgn_hybrid_v3/main.tex` and `supplement.tex` from measured
   evidence. Replace every partial-results claim, table, abstract, and
   conclusion that depends on incomplete data.
2. Regenerate `preliminary_table.csv` and its provenance file, and any manuscript
   figures, from the final evidence snapshot.
3. Rebuild the paper with the commands in
   `paper/star_tgn_hybrid_v3/README.md`.
4. Update `submission/START_HERE.md`, `cloud/star_v3/HANDOFF.md`, and
   `docs/implementation/STAR_TGN_PROGRESS.md` with the final status.
5. Regenerate the release archive with
   `scripts/package_star_v3_delivery.py` and verify the external manifest.
6. Re-run focused local non-training tests and final review. Do not claim
   completed experiments until their status files say `completed`.

Reporting rules:

- Report LANL and synthetic results separately.
- Keep absolute AP differences, paired intervals, and operating-point behavior.
- State multiple-comparison and prior-LANL-exposure limitations.
- Do not describe a null hybrid result as a win.
- Do not attribute legacy metrics to STAR-TGN v3.

## 9. Warnings

- The entire STAR-TGN v3 change is uncommitted. A reset or clean would destroy
  it. Make a backup or safety commit before large edits.
- Do not run training, preprocessing, or cloud analysis regeneration on Windows.
- Do not launch an automatic replacement instance; every session needs explicit
  approval and a fresh budget check.
- Old legacy result directories fail their own older integrity manifests. Leave
  them untouched; the v3 API deliberately does not rewrite them.
- Never place credentials, tokens, or private keys in the repository, logs, or
  paper artifacts.
- The report and slides are complete for Phase I, but their measured claims must
  remain consistent with the final experiment status.

## 10. Copy-paste prompt for the next model

> You are continuing the STAR-TGN Phase-I major project. Read
> `docs/implementation/CONTINUATION.md`, `docs/implementation/STAR_TGN_PROGRESS.md`,
> `cloud/star_v3/HANDOFF.md`, `submission/START_HERE.md`, and
> `.build/review-night.md` first. Do not reset, clean, stash, or switch the git
> working tree; the STAR-TGN v3 work is uncommitted and is the primary copy. Do
> not train or preprocess locally. Do not invent results. The next milestone is
> resuming AWS jobs `006-train-auth` and `007-train-flow` with a new bounded
> `c7i.2xlarge` worker, then regenerating final `008-analysis`, reconciling the
> provisional first-night official-TGN runs, and updating the paper from
> measured evidence. Confirm budget, quota, credits, and instance state before
> launching anything.

## Appendix: prior worker facts

- Previous worker: `i-0a06679a23c9a89b1`, `c7i.2xlarge`, `us-east-1`, launched
  21:37:48 IST on 6 November, hard termination 07:38:06 IST on 7 November.
- The normal queue deadline was earlier, around 07:25-07:28 IST.
- Main queue ran as a cloud-init process `queue_worker.py`; there was no
  `star-worker.service`.
- `star-synthetic.service` completed the synthetic matrix.
- `star-analysis-v9.service` regenerated analysis snapshots.
- Training source bundle: `bundles/v7.zip`, SHA-256
  `8228075b2d0a851ac159fe10382b5c7a6b784665c8aedb015eb3c1cf8b444aed`.
- Analysis bundle: `bundles/v9.zip`, SHA-256
  `179874a4954c175435824550a39bbc70a44927925afd5c31eed12bb51d5dea7b`.
- Environment snapshot: `cloud/star_v3/environment_snapshot/` and S3
  `results/009-environment/`.
- No environment variables or credentials were collected.

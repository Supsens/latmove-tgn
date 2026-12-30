# Flow continuation — 15 November 2026

> **Execution instructions superseded:** use the
> [Kaggle/Colab-only plan](../../phase2_online_only_plan_2026-11-15.md).
> The checkpoint inventory and source provenance below remain useful. AWS
> launches and account recovery are no longer prerequisites or next actions.

## Budget and access

User confirmed **up to USD 100 total for the new account** during this
continuation, superseding the initial USD 4-only reply. Account `103832245429`,
profile `latmove5`, region `us-east-1`. This includes the initial flow run;
individual sessions remain bounded. The original account's ceiling is separate.

Before continuation: no pending/running/stopping/stopped EC2 instances.
Cost Explorer returns `DataUnavailableException`, credit-balance reads are
denied by the current IAM policy, and the zero-spend Budget reports USD 0 after
credits with an old update timestamp. None establishes current remaining credit.
Do not treat missing billing data as zero cost. Initial flow session reserved
USD 4; reserve a further **USD 4** for this session, leaving **USD 92 unallocated**
until actual billing reconciles the reservations (not a measured cash balance).

Refreshed on-demand CPU price: `c7i.xlarge` **USD 0.1785/hour** in us-east-1,
effective 1 November. Six hours is at most USD 1.071 compute, plus encrypted
40 GiB gp3, IPv4, snapshot storage and requests. The USD 4 envelope includes
those overheads. No automatic replacement or unbounded run queue.

Quota API currently reports Standard vCPU **0**, despite the prior successful
4-vCPU launch; the requested increase to 16 remains `CASE_OPENED`. GPU increase
to 8 is also `CASE_OPENED`. Launch availability must be checked rather than
assuming quota approval. The existing public subnet and no-ingress group are valid.

## Verified previous state

The previous source archive is pinned to SHA-256:
`a9919dfea76cb37b78aff789e18b7f2aeaa351d4a8d7576c9f7d6d939f30d489`.
Original inputs, caches and evidence remain under
`s3://latmove-flow-103832245429/flow-session/`.

- Driver log ends with `checkpoint saved before runtime/interruption limit`.
- Four attention-TGN and four GRU grid candidates have saved `expert.pt` plus
  `training.pt`; both validation selections are saved.
- Base TGN has one completed grid candidate and a second partial checkpoint.
- **No completed final run markers or hybrid evaluation exist yet.** The
  original runner performs all selected expert grids before exporting results.
- S3 cache contains ten optimizer checkpoints and nine exported experts.
- The bootstrap's periodic sync script references an unexported `$S3` in a new
  systemd process. It cannot resolve the intended destination. Final foreground
  upload preserved the artifacts, but the promised 30-second durability was
  not established by that bootstrap.

Prepared dataset: `57abf56c908e13c03de517c7ebc82d44968d901d0880c35ff4402d43ff62b85f`.
Parent auth dataset: `5e296cc970ac2b377e69931d2828ee37843d7902980ec594378a96f281e92b8b`.
Flow availability is not universal: the saved manifest reports 1800-second
matched fractions of about **6.00% train, 2.61% validation and 0.59% test**.
Flow features are a testable hypothesis, not an assured improvement.

## Implementation and work order

`cloud/phase2/flow_continue.py` calls the original archived runner with its
unmodified trainers/features/model selection, using an isolated copy of the old
cache. It checks module import origins, reconstructed data/scaling/protocol,
optimizer signatures and complete-checkpoint fingerprints before resuming.
Imported-byte hashes are recorded at import; no retrospective hashes are invented.

Ordering is based only on saved work, not test performance:

1. Seed 42 attention-TGN + GRU + exact mean + four learned-hybrid/ablation variants.
2. Seed 42 base TGN + supervised XGBoost + rarity + Isolation Forest.
3. The same two stages for each of seeds 43-46 until the runtime bound.

The focused inventory is **55 final runs** (11 methods x 5 seeds), not the entire
historical 75-run flow matrix. STAR v1/v2, GraphSAGE and official-reference flow
rows remain explicitly deferred. Each completed stage regenerates and verifies
hashes, metrics, event alignment, checkpoint expert fingerprints and exact
same-expert mean arithmetic. Five-seed uncertainty follows completed predictions.

`cloud/phase2/flow_sync.py` uploads private, hashed copies into immutable blobs,
then commits a snapshot manifest and updates `latest.json` last. Inconsistent
completion markers are withheld. Interrupted upload leaves the preceding
pointer intact. Restore verifies manifest/blob hashes. Periodic sync gets its
bucket/prefix explicitly, retries failed uploads and has a final synchronous
attempt plus a separate success/failure receipt. Original evidence is untouched.

## Execution envelope

New prefix: `s3://latmove-flow-103832245429/flow-session-02/`.
One `c7i.xlarge`; 360-minute independent shutdown with terminate-on-shutdown.
Training deadline +320 min; subprocess cutoff +325 min; final upload bounded
before the hard stop. PyTorch CPU version pinned to the earlier reported 2.15.0.
Cloud-only tests and lint gate precede research execution. All model fitting,
dataset feature/scaling work, verification and scientific analysis stay on AWS.

## Execution status: blocked before instance creation

`RunInstances --dry-run` returned `DryRunOperation` (IAM authorization accepted),
but the real launch returned **`Blocked`**:

> This account is currently blocked and not recognized as a valid account.

No new-account worker was created. A separately bounded verification-only
launch on the original approved account **also returned `Blocked`**, with no
instance created. Dry-run success does not establish account eligibility or
available quota. Stop launches until AWS clears the relevant account.

Original-account refreshed usage: USD **88.3515251172** before credits across
September through the November 15 query boundary, November estimated. Its
remaining original USD 100 ceiling is **11.6484748828** before billing lag and
storage/transfer; the attempted verification reserved at most USD 1 but started
no compute. The new account's confirmed USD 100 allowance remains separate.
Staging/read/copy requests can still incur normal S3 request/storage charges.

**Verification status:** new code and regression tests are implemented but
**not executed**. All optimizer, real checkpoint, snapshot and result-audit
verification is staged for AWS. No laptop test/training run was substituted.
The ten optimizer/nine expert files are verified as S3 inventory only; their
signature and fingerprint checks are pending the cloud gate. Existing prior
33-test receipts do not validate these new changes.

Prepared verification-only source/input mirror:
`s3://mlcha-2026-908768512420/latmove/phase2-20261115/flow-verification/`.
It contains the original flow ZIP and copied cache/results. Prepared flow data
is read from the original account's existing `005-prepare-flow/lanl-flow/`.
The mirror is for checkpoint compatibility verification, not an assertion that
continued experiments have run. Its bootstrap executes the test suite, Ruff,
a real S3 snapshot round trip and `flow_continue.py --audit-only` on seed 42.

## Account-owner action and next commands

Sign into **account 103832245429 (`latmove5`)** and resolve the account
verification/billing notice using AWS's requested checks. If unclear, open the
AWS Support **Account and billing → Account verification** case at:
https://support.console.aws.amazon.com/support/home?region=us-east-1#/case/create?issueType=customer-service&serviceCode=account-management&categoryCode=account-verification

Send any requested verification documents only through AWS. Tell the next agent
when AWS confirms the block is removed. The original account also needs its
own resolution before it can be used for verification; there is no need to
create additional accounts for this implementation.

Once eligibility is restored, refresh identity, billing and active instances,
then launch the new-account continuation using its own profile:

```powershell
aws sts get-caller-identity --profile latmove5 --region us-east-1
aws ec2 describe-instances --profile latmove5 --region us-east-1 --filters "Name=instance-state-name,Values=pending,running,stopping,stopped"
aws ec2 run-instances --profile latmove5 --region us-east-1 --cli-input-json file://cloud/phase2/launch-flow-continue.json --user-data file://cloud/phase2/bootstrap_flow_continue.sh
```

This first continuation bootstrap runs the mandatory cloud verification gates
before research work. Its current controller version is v3. Inspect returned
launch receipt and the first committed S3 snapshot; an attempted launch or
bootstrap-ready marker alone does not demonstrate active training. Do not
promise a hybrid win or a five-seed completion time before measured results.

Controller v3 (344 packaged files) is staged in both prefixes, SHA-256:
`ab394fc2b94f4660a26694d3a8f12e8d59b2bd0bf6895c0d41934c8ec7e03db1`.
Closing queries confirmed no pending/running/stopping/stopped instances in either
account in us-east-1. The verification-only path on the original account is:

```powershell
aws ec2 run-instances --profile default --region us-east-1 --cli-input-json file://cloud/phase2/launch-flow-verify.json --user-data file://cloud/phase2/bootstrap_flow_verify.sh
```

Use that command only after the original account is restored and its remaining
allowance is refreshed. If the new account is restored first, its continuation
already contains the cloud test/lint/checkpoint gates, so separate verification
compute is unnecessary. No running job is being monitored in the background.

## Resume procedure

For a later session, download `latest.json` and its referenced snapshot via
`flow_sync.py restore --bucket ... --prefix flow-session-02 --root EMPTY_PATH`.
Use the restored `cache/` and `evidence/results/` with the same pinned training
archive; inspect the saved stage and import receipts. The original bootstrap is
for the first continuation import only: do not rerun it over a later snapshot
and discard progress. Every later launch gets its own source/controller receipt,
S3 prefix, budget reservation and client token.

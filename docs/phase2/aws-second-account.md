# Second AWS account — continuation setup

> **Archived setup guide.** The user has moved execution to hosted Kaggle and
> Colab only. Use [the active plan](../../phase2_online_only_plan_2026-11-15.md);
> no new AWS setup or account recovery is required for that plan.

## Current account status — 15 November 2026

The account is configured: **`103832245429`, profile `latmove5`, us-east-1**.
The user confirmed **USD 100 total additional allowance**, including its first
flow session. No further credentials/account setup is needed to stage code.
However, actual EC2 launch now returns **`Blocked`** (AWS account verification),
including on the original account. The account owner must resolve AWS's console
notice/support case before new compute can start. Read-only S3 access still works.

See [flow-session-02.md](flow-session-02.md) for the staged, source-pinned resume,
saved checkpoint inventory, cloud verification commands and account-owner action.
Everything below is the earlier setup checklist retained for reference.

Prepared 13 November 2026. The next training backlog includes historical LANL
authentication completion, completed-flow comparisons and separately versioned
model experiments. The existing account has roughly USD 11.76 of its original
USD 100 allowance left before the new audit session and billing lag. Prepare
the second account now; its credit balance is not automatically an approved budget.

## What to send back

1. **AWS account ID and local CLI profile name**, preferably `latmove-phase2`.
2. **Region**: `us-east-1` is preferred because the existing data is there.
3. **Confirmed additional project spending ceiling** and eligible AWS credit
   amount/expiry. The offered USD 200 needs to be confirmed as either credits or
   an additional project allowance; record both separately.
4. **CPU quota**: EC2 → Service Quotas → Running On-Demand Standard
   (A, C, D, H, I, M, R, T, Z) instances, at least **8 vCPUs** for one
   `c7i.2xlarge`. Report if it is lower or an increase is pending.
5. **GPU quota, only for optional Qwen fine-tuning**: at least 4 vCPUs in
   Running On-Demand G and VT instances for a `g4dn.xlarge`, subject to
   current price and availability. Core research can proceed on CPU.
6. Whether this is a fresh account or already has workloads that must be
   included in spending attribution.

Configure credentials on this machine, not in chat. Use IAM Identity Center
where available:

```powershell
aws configure sso --profile latmove-phase2
aws sso login --profile latmove-phase2
aws sts get-caller-identity --profile latmove-phase2 --region us-east-1
```

For an existing IAM setup, use `aws configure --profile latmove-phase2` locally.
Do not paste access keys, secret keys, session tokens or root credentials into
messages or project files. Tell me the profile name once the identity command works.

## Permissions and infrastructure needed

The control-plane identity needs EC2 describe/run/tag/terminate, SSM inspection
and commands, S3 artifact access, pricing/quota/billing reads and `iam:PassRole`
for the dedicated worker role. If I am to create the infrastructure, it also
needs permission to create the project security group, worker role, policies and
instance profile. An administrator can instead create these and supply their names.

Worker role (instance profile):

- EC2 service trust and `AmazonSSMManagedInstanceCore`.
- S3 list/get for required inputs, and list/get/put for its dedicated output prefix.
- KMS decrypt/encrypt only if a chosen bucket uses customer-managed KMS keys.

Use a public subnet with Internet routing and an **empty inbound security group**;
SSM provides access. Supply subnet and group IDs if already provisioned.
No SSH key pair or open SSH port is needed. Workers use IMDSv2, encrypted
delete-on-termination gp3 disks, an independent runtime shutdown, and
instance-initiated shutdown behavior `terminate`.

## Existing data access

Existing bucket: `mlcha-2026-908768512420` in account `908768512420`.
Relevant inputs:

- `latmove/star-v3-20261106/` — prepared datasets, historical source bundles,
  checkpoints and partial results.
- `latmove/phase2-20261111/` — initial live/ablation evidence.
- `latmove/phase2-20261113/` — canonical audit session.

After the new account's role exists, I can configure scoped cross-account
read-only access using the existing account, or copy the required immutable
inputs into a new same-region bucket. The role needs an identity policy and
the old bucket needs a matching bucket policy for cross-account reads. Supply
the new role ARN; do not make the bucket public. Historical outputs stay intact.
New results and caches receive a separate account/session/source identity.

## What I will handle once access works

Verify credits, prices and quotas; provision the scoped worker/S3 setup;
verify copied artifact hashes; measure a bounded fresh work unit; and schedule
the remaining comparisons against the confirmed allowance. GPU work is
conditional on quota and useful baseline evidence. The core detector continues
independently of the optional decision-model experiment.

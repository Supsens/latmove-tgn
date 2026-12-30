# Runtime amendment — Kaggle/Colab only

**Effective:** 15 November 2026, following the user's final instruction
"leave local only online" and request to continue remaking the plan.

## Authoritative scope

Active execution plan:
[`phase2_online_only_plan_2026-11-15.md`](../../phase2_online_only_plan_2026-11-15.md).

- Approved compute: **hosted Kaggle and hosted Google Colab notebooks**.
- This covers training, preprocessing, fitting/calibration, inference experiments,
  verification/tests, result regeneration and document compilation/rendering.
- The laptop is used for browser interaction, source/document edits, file
  packaging, uploads/downloads and artifact storage. It does not run research
  jobs, model inference, benchmarks or a local lab/dashboard service under this plan.
- AWS launches, S3 input/output dependencies, SSM and account recovery are removed
  from the active workflow. Existing AWS source/evidence copies remain historical.
- Start on available free notebook resources. No paid subscription or transfer
  of the earlier AWS budget to another provider is authorized by this amendment.

The earlier laptop CPU/GPU proposal and temporary instruction to leave Kaggle
are superseded by the final online-only instruction. No new local-runtime
authorization should be inferred from those earlier messages.

## Scientific protocol and identity

The original `research-protocol.md` remains byte-for-byte unchanged so archived
protocol hashes remain meaningful. This amendment changes execution providers,
storage, scheduling and explicitly documented scope priorities. It does not
change the registered labels/partitions, feature causality, validation grid,
threshold selection, seeds or requirements for independent held-out evidence.

For each new notebook task, record both the original scientific protocol hash
and this runtime amendment's hash, together with code/data/configuration hashes,
provider/device/dependencies, notebook and dataset version, checkpoint lineage,
measured timing and durable output location. A revised device/trainer/dataset
projection gets its own identity and compatibility audit.

Resume historical CPU experts with original source and verified signatures.
Changing provider does not prove optimizer equivalence; test interrupted versus
uninterrupted execution and frozen-score parity on the actual target runtime.
Previously audited public predictions can remain evidence even when full weights
are absent; disclose the difference rather than asserting a new checkpoint audit.

## Implementation status

The existing `require_cloud()` recognizes Colab/Kaggle on Linux. No runtime code
was changed by this planning amendment. AWS-specific bootstraps are not portable
notebook launchers. A new provider-neutral adapter, storage/restore implementation,
two notebook entry points and online verification are required before execution.

The flow continuation/snapshot tests staged on 15 November remain unexecuted.
Historical passing test receipts apply only to their original source versions.

The initial priority is preservation and verification of already-downloaded flow
data/checkpoints, followed by the seed-42 core comparison and five-seed expansion.
Full remote Wazuh/held-out session work depends on an authorized remote log source;
notebook replay is not a substitute for new real activity.

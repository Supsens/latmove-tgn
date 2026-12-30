# Private full-stream GPU evidence, 2026-11-25

| Scope | Failed exact version | Dependency-only retry | Formal evidence required |
|---|---|---|---|
| Prepared LANL | v2, ERROR, before scoring | [private v3](https://www.kaggle.com/code/supsen/latmove-kev-lanl-frozen-replay-20261124/versions/3) | 100,052 validation and 250,050 test rows |
| Public simulation | v1, ERROR, before scoring | [private v2](https://www.kaggle.com/code/supsen/latmove-kev-synthetic-auth-transfer-20261124/versions/2) | 18,109 validation and 90,000 test rows |

The two downloaded failed versions each allocated a Tesla T4. PEFT 0.21.0 attempted to load its optional TorchAO dispatcher during frozen LoRA loading; the provider image contained incompatible TorchAO 0.10.0. No precision receipt, held-out predictions, or completion receipt was produced. Logs: `../raw/kev_lanl_v2/*.log` SHA-256 `6fb41f777e2b1c43d6fb3d91385a4d0979ad79b56eca020aab4aa8982da509bb`; `../raw/kev_external_v1/*.log` SHA-256 `4bfeab2559cb388d6a68ab504d2b86c241964c35ca1f4602ad5468ff7d7da75f`.

One retry per failed job was accepted on the private, free Tesla T4 configuration. The **only** changes were the two end-of-setup commands already used by the successful CPU panel v2: remove the unused TorchAO package from the transient job image and assert PEFT no longer dispatches to TorchAO. The weights, training probe, versions, precision cutoffs, batching, scoring, run limits, and input attachments were unchanged. Submitted LANL and simulation notebook hashes respectively: `763a39b3e3586ac4208744c58595c68ef1b7a50719a5aa57e083dc376ffd0299`, `49a9477f312be12357d14253609fd9d0f8ea4a63a180ab03c30b30bc4f0d62b2`. Every cell's type and joined source matched private provider readback, including the new setup. The readback metadata reports private, GPU true, TPU false, NvidiaTeslaT4. The provider normalizes source line representation and drops version suffixes in its displayed source lists; exact inputs and weights are hash-gated during execution.

Observed at 2026-11-25 03:14 UTC: both corrected versions RUNNING; no result accepted on the basis of submission or activity. A T4 precision route must first agree with CPU BF16 on 96 training-only rows, both heads finite, max absolute difference ≤0.035 and Spearman ≥0.98. Neither route passing means stop, not change the gate. The later training-only batching decision and exact full-row/identity checks remain required. No partial AP.

Startup checkpoint: both live provider logs confirmed allocation of a Tesla T4 (7.5), successful removal of TorchAO 0.10.0, and entry into the frozen CPU-BF16-reference precision probe. The original checkpoint-loading error is past; this is not a passed parity result.

**Final at 2026-11-25 03:22:58 UTC: both provider statuses ERROR; both stopped as required by the scientific precision gate.** The original package issue was resolved. Neither allowed GPU route met both-head agreement on the 96 training-only rows. Neither job emitted a precision-pass receipt, held-out prediction Parquet, or full completion receipt. LANL output contained just the runtime record and provider log; simulation output contained just the bound input manifest and provider log. Both GPU runs scored **zero validation rows and zero test rows** (not an AP of zero); the GPU's separate LANL panel and queue were not reached. No new retry or revised cutoff is part of this protocol.

| Scope and version | T4 dtype | Released max Δ / Spearman | Tuned max Δ / Spearman | Both heads pass? |
|---|---|---:|---:|---|
| LANL v3 | FP16 | 0.004259 / 0.991196 | 0.036558 / 0.929300 | No |
| LANL v3 | FP32 | 0.004210 / 0.990776 | 0.037774 / 0.926221 | No |
| Simulation v2 | FP16 | 0.004081 / 0.992254 | 0.036045 / 0.940315 | No |
| Simulation v2 | FP32 | 0.004223 / 0.991970 | 0.035776 / 0.942254 | No |

Exact numeric values, file digests, version identifiers and counts are in `failure_receipt.json`, checked against the complete version-specific provider output. These are numerical agreement diagnostics against reference scores, not detection performance. Native BF16 hardware, if separately available and authorized later, remains a possible evaluation route; no native accelerator allocation or full-stream result is implied.

For a **future** protocol-compliant complete job only, retrieve exact output to a new private directory (see `../PRIVATE_JOBS.md`). The following verification syntax illustrates the audit; the actual versioned failure outputs named here intentionally **cannot** pass:

```powershell
$env:PYTHONIOENCODING = 'utf-8'
.venv/Scripts/python.exe results_final_delivery/cloud/audit_full_kev.py --study lanl --download results_final_delivery/cloud/raw/kev_lanl_v3/kev_replay --out results_final_delivery/cloud/kev_lanl_v3_full
.venv/Scripts/python.exe results_final_delivery/cloud/audit_full_kev.py --study external --download results_final_delivery/cloud/raw/kev_external_v2/kev_external_transfer --out results_final_delivery/cloud/kev_external_v2_full
```

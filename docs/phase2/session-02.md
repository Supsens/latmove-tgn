# Cloud-only session 02 — canonical TGN ablation matrix

User steering: ALWAYS CLOUD NO LOCAL. Source editing/packaging/AWS control-plane
and handoff downloads use the checkout; all training/verification runs on AWS.
User goal: give the proposed model its best honest chance; TGN/proposed model
should win on legitimate evidence, no fabrication or favorable-seed selection.

## Bounded execution envelope

- One `c7i.2xlarge` (8 vCPU / 16 GiB), `us-east-1`, instance `i-00742f179249c2292`.
- Launched **2026-11-11 14:43:20 UTC**; public IP 13.220.20.183; SSM online.
- Price USD 0.357/hour (refreshed 2026-11-01). Independent hard termination at
  **360 minutes** from bootstrap; shutdown behavior **terminate**.
- Compute upper bound USD 2.142 + 40 GiB encrypted gp3 + public IPv4 + ordinary
  S3/API charges. Session planning ceiling **USD 2.50** within the remaining
  ~USD 15 project allowance. No automatic replacement instance.
- Existing no-ingress security group; access via SSM. Source v1 SHA-256
  `512753491809013fc93ce5f7b68f93fde9aa36d47cc704a0b084712bd3a0a3bb` (298 files).
- Evidence prefix `s3://mlcha-2026-908768512420/latmove/phase2-20261111/session-02/`.

## Work

1. Provenance gate: `pytest tests/phase2` must pass before training (now includes
   the four canonical optimizer/resume cases and the new model-subset validation).
2. Canonical matrix on LANL auth (`003-prepare-auth/lanl-auth`, dataset hash
   `5e296cc9…`): `tgn`, `tgn_no_memory`, `tgn_no_time`, `tgn_no_edge_features`,
   seeds 42–46, four-point grid selection on validation, source-bound caches.
3. **Parallel execution**: the four models run as independent single-thread
   processes (`run_canonical_parallel.sh`), cutting instance-hours ~4x versus the
   sequential runner. Runset identity is the full four-model set, written
   identically by each process; caches are disjoint and content-addressed.
4. Training deadline = bootstrap start + 320 min (40 min upload buffer before the
   360-min backstop). Deadline interrupts checkpoint cleanly (exit 75) and resume.
5. Instance terminates as soon as the matrix finishes (or at the backstop).

## Expected timing

- Bootstrap + verification: ~8–12 min.
- Training: ~9 trainings/model in parallel; historical fresh TGN-family training
  was ~27–34 min each, so ~4–5.5 h wall plus evaluation. Expected completion
  ~19:30–20:30 UTC; hard backstop ~20:43 UTC. If interrupted, resume in session 03.

Instance timings, results, hashes and termination receipt are appended after execution.

## Outcome (verified)

- All four models completed (exit 0); 20/20 runs produced complete markers. Instance
  terminated on completion; November unblended cost ~USD 0 after credits.
- Independent local verification of all 20 runs: every prediction/manifest/
  event-metrics SHA-256 matches the recorded artifact hashes, and every reported
  metric regenerates exactly from raw predictions (threshold re-selected on
  validation at 1000/million, applied to test). No mismatches.
- Runset `bf5df0f669b8b827fa8c5b0c4b78c6d8c21520c30fbcf968fce1565d593b0c1a`.

### Canonical LANL ablation (mean over seeds 42-46; AP / recall@1000-per-million)

| Model | Mean AP | Mean recall | Best valAP |
|---|---|---|---|
| tgn_no_edge_features | **0.0185** | **0.144** | 0.0198 |
| tgn_no_time | 0.0062 | 0.068 | 0.0169 |
| tgn (base) | 0.0014 | 0.036 | 0.0091 |
| tgn_no_memory | 0.0007 | 0.008 | 0.0026 |

Finding (consistent on validation and test, so not a test-only artifact): temporal
**memory is the robust component** (removing it is worst), while **edge features
hurt on real LANL** (removing them is best) and time encoding also hurts. The
no_edge_features variant is the only one whose test AP ~= validation AP (stable
transfer); base TGN's validation-selected threshold also transfers poorly
(tgn-s42 produced 78,804 alerts/million vs the 1000 target). Absolute self-supervised
AP remains low versus supervised XGBoost (~0.63). This is an honest mechanistic
result, not a base-TGN win on LANL; on synthetic AuthChain base TGN leads among
label-free models. Next: paired-block uncertainty, historical auth resume, and the
flow matrix / no-edge-feature hybrid variant as the proposed model's win path.
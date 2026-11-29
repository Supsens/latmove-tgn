# Cloud-only session 03 — canonical result audit and uncertainty

Prepared 13 November 2026. All execution/verification is on AWS. Local changes
are source edits, source packaging and cloud control-plane operations.

## Refreshed budget

Cost Explorer usage before credits, September through 14 November query boundary:

- September: USD 56.0155022343 (final).
- October: USD 22.7936004850 (final).
- November: USD 9.4315603905 (estimated).
- Total: **USD 88.2406631098**, remaining **USD 11.7593368902** of the original
  USD 100 project ceiling under the existing account-wide attribution rule.
- Free Tier credits: **USD 111.77**. No active EC2 workers at preflight.

Earlier September figures omitted usage visible in the refreshed query. Credits
offset charges but do not increase the project allowance. Billing lag and
ongoing storage remain relevant.

## Bounded envelope and work

One `c7i.2xlarge`, `us-east-1`; refreshed on-demand price **USD 0.357/hour**,
effective 1 November. Independent hard termination at **100 minutes** from
bootstrap. Maximum compute USD 0.595 plus 40 GiB gp3, public IPv4 and S3/API
overhead; session ceiling **USD 1**. Terminate immediately on success/failure;
no automatic replacement. Analysis subprocess timeout 70 minutes.

1. Run `pytest tests/phase2` and scoped Ruff on the cloud worker.
2. Verify the original session-02 source ZIP hash and independently reconstruct
   the recorded Python/dependency source identity and registered protocol hash.
3. Require all 20 model/seed identities; verify every recorded artifact hash,
   validation-grid choice, source-bound expert identity, mechanism flags and
   frozen checkpoint parameter fingerprint.
4. Require identical chronological validation/test event identities across all
   paired runs and verify declared partition counts, positives and boundaries.
5. Regenerate saved primary metrics and decisions exactly; compute the registered
   100/1,000/10,000 validation-budget sensitivity with attainable count resolution.
6. Compute all three prespecified ablation-minus-base AP contrasts with 2,000
   paired day-block/seed bootstrap replicates. Preserve ties and all negative
   contributions; verify the efficient method against the historical weighted
   bootstrap on a fixed tied-score example. Report marginal and Bonferroni
   family-wise percentile intervals, explicitly acknowledging approximate coverage.
7. Persist audit, per-seed/summary CSV, paired JSON, hashes and Markdown results;
   update the manuscript from cloud-generated evidence after successful audit.

## Provenance boundary

Session-02 mirrors final run checkpoints and embedded receipts, not its full
runtime optimizer/cache invocation history. This session verifies archived
source, validation selection, artifact identity and checkpoint fingerprints;
it cannot reconstruct missing optimizer logs or total fresh training cost.
Historical official-reference runs remain outside this canonical analysis.

The second-account setup is documented in `aws-second-account.md`.

## Launch receipt

- Instance **`i-03645e4cd00c14366`**, launched **2026-11-13 12:48:09 UTC**.
- Source archive v1 SHA-256:
  `a1e16a8bbe644cf49b7ed4cc3c3a131398cb8127e3e03e8ce274b5e5a31a0a2e`.
- Evidence prefix:
  `s3://mlcha-2026-908768512420/latmove/phase2-20261113/session-03/`.
- Launch used the inspected no-ingress security group, SSM worker profile,
  available Ubuntu 24.04 AMI and the checked public subnet.
- Independent 100-minute shutdown begins at bootstrap. Completion, audit,
  verification and termination receipts will be appended after execution.

### Attempt 01 gate outcome

Cloud tests passed **32/32** in 3.99 seconds, including weighted/tied-score
bootstrap parity. Scoped Ruff found line-length/import formatting plus a Unicode
dash; the strict gate stopped before analysis, return code 1. The worker shut
down at 2026-11-13 12:49:46 UTC (approximately 97 seconds after launch).
All first-attempt evidence is preserved under `attempt-01/` and source under
`v1/`. Formatting was corrected in v2. A manually reviewed second attempt
remains within the same USD 1 aggregate envelope; no auto-replacement was used.
The second attempt also generates the paper's LaTeX results artifact and compiles
the staged manuscript on AWS using portable font fallbacks.

### Attempt 02 launch receipt

- Instance **`i-068459bacbbf590d9`**, launched **2026-11-13 12:53:35 UTC**.
- Source v2 SHA-256:
  `b710f320a75d2935b6ff9b87cc1e329d96759cea55653bf55d3252585655b2ff`.
- The launch explicitly used a new client token after inspecting the failed
  gate and confirming no active instance. All hard bounds and aggregate ceiling
  remain as above. Attempt-02 evidence also receives its own durable prefix.

### Attempt 02 integration fix

Cloud tests and scoped Ruff passed. Archived source/protocol, runset and the
first checkpoint/source identity checks passed. Analysis exposed a format mismatch
in the new verifier: historical `event_metrics.json` includes full precision-recall
arrays, while the manifest/completion metrics deliberately omit those arrays.
The new verifier incorrectly compared the full file to a scalar-only dictionary.
It was corrected to verify both scalar summaries and the full serialized PR
curves exactly, with a regression test that rejects tampering in either surface.
No historical artifact or reported metric was modified. Failure shut the worker
down at **12:55:17 UTC**, roughly 102 seconds after launch. Attempt-02 evidence
and source v2 are preserved. A further manually reviewed v3 attempt stays inside
the aggregate USD 1 ceiling (prior compute approximately USD 0.02).

### Attempt 03 launch receipt

- Instance **`i-0390cb9f8b421db54`**, launched **2026-11-13 12:57:28 UTC**.
- Source v3 SHA-256:
  `3b4e5cbad86558b261ef746ce2b2a8299d3d91467e1a8621e3fc5dea56b6242b`.
- Evidence is additionally mirrored under `attempt-03/`; previous attempt
  sources and logs stay intact. Same 100-minute bound and aggregate USD 1 ceiling.

### Attempt 03 analysis outcome / paper dependency

**Analysis completed successfully:** 20/20 source/checkpoint/artifact audits,
60 operating-point rows and three paired contrasts. Cloud tests **33/33** and
scoped Ruff passed. Each contrast used 2,000 replicates, nine day blocks and five
training seeds; no replicate lacked positives. Audited outputs are preserved
under `attempt-03/evidence/analysis/` and mirrored to the local evidence folder.

The staged paper build then stopped because the minimal TeX installation omitted
the legacy font metrics used by hyperref (`pzdr`). This does not invalidate the
completed analysis. Added the required `texlive-fonts-recommended` dependency.
A separate lightweight paper-only completion uses `c7i.large`, no Python ML
environment and no model/dataset execution: build from the audited results,
verify the generated PDF text/hashes, and render preview pages on AWS. Its
60-minute bound/ceiling USD 0.20 stays inside session 03's aggregate USD 1 ceiling.
Attempt-03 failure/analysis receipts remain intact.

### Paper-only completion launch

- Instance **`i-0f865ee4e68425885`**, launched **2026-11-13 13:05:13 UTC**.
- Refreshed `c7i.large` on-demand price **USD 0.08925/hour**, effective 1 November.
- Source v4 SHA-256:
  `751719f07610815e1d93026b1a3d60ded09017e19bb5a6d16edbff7aa2727012`.
- Independent hard termination at 60 minutes; compute bound USD 0.08925 plus
  encrypted 30 GiB gp3, IPv4 and ordinary API/S3 overhead. Paper-stage ceiling
  USD 0.20, inside the unchanged USD 1 aggregate envelope.
- Builds from the successful attempt-03 analysis, verifies all its hashes,
  and adds the explicit non-conclusive family-wise interpretation to the paper.

The lightweight completion worker initiated shutdown before publishing S3
evidence or registering SSM. EC2 confirms termination, but its returned console
output is empty, so the precise early-bootstrap failure is **unknown**. Bootstrap
was hardened to install the known-working venv AWS CLI before the TeX package
batch and tee early logs to the EC2 console. Subsequent package failures then
have a durable S3 status/log. A manually reviewed paper-only attempt preserves
all successful analysis, stays within the aggregate USD 1 ceiling and does not
rerun training or statistical analysis.

### Hardened paper-only attempt

- Instance **`i-0d42f25cf4c9483ef`**, launched **2026-11-13 13:13:49 UTC**.
- Source v5 SHA-256:
  `8f06826e2b636ad18531839289a689fd7f0f8776fff58f267d14bafc0fbdbcc4`.
- Same `c7i.large`, 60-minute hard bound and aggregate USD 1 session ceiling.
  No active worker was present before launch. SSM registered successfully and
  the early bootstrap log reached `attempt-05/bootstrap.log` before installing
  document packages. Analysis and training are not rerun by this stage.

## Completion and handoff

Paper-only attempt 05 **passed** (return code 0), finished
**2026-11-13 13:15:34 UTC**. Three XeLaTeX passes and BibTeX produced a
**3-page staged manuscript**. The cloud stage verified all audited-analysis
artifact hashes, required AP/difference values and the non-conclusive
multiplicity interpretation in extracted PDF text, generated all three PNG
preview pages and wrote a hashed delivery receipt. Previews were inspected:
tables/text are readable without clipping; final compilation has no overfull-box
or unresolved-reference warnings. IEEEtran's initial font-shape warnings are
resolved by the visible TeX Gyre defaults and retained in the logs.

- Updated PDF: `paper/phase2/main.pdf`.
- Editable generated result section: `paper/phase2/canonical-results.tex`.
- Delivery receipt: `paper/phase2/paper-receipt.json`.
- Complete cloud build logs, text, previews and receipt:
  `docs/phase2/evidence/session-03/paper-complete/`.
- Canonical audit/metrics/uncertainty:
  `docs/phase2/evidence/session-03/analysis/`.
- PDF SHA-256:
  `008b4bdf552092dc8ca6e3de321932f9dfdec286f98d44e0a651df073eb564db`.
- Analysis-manifest SHA-256:
  `9cc01c2acefe88eed13630c6999abc2e0605a048b5c15d6af7285aba199a0837`.

Final EC2 preflight query found **no pending/running/stopping/stopped workers**.
All stages remain within the aggregate USD 1 bounded envelope; exact billed
session cost awaits Cost Explorer lag. Free Tier credits still report USD 111.77
at the closing query, so that balance is not used as a real-time cost meter.
No new training or local verification execution took place in this session.

Next: establish the second-account CLI profile/budget/quota and scoped artifact
access, then measure and schedule remaining historical authentication/flow work.
Freeze the serving candidate under the registered validation/latency rule before
collecting independent held-out lab sessions across days. The paper is a staged
verified-results draft, not a finished submission manuscript.

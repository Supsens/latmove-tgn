# STAR-TGN implementation ledger

Approved plan: user message of 2026-11-06. First deliverables are Phase-I report and 11-slide presentation. Full hybrid, causal flow, cloud experiments, and paper follow.

## Constraints
- Approved title and Team05 identity from Downloads/pmajor.pdf.
- No laptop training or experiment preprocessing. Local artifact generation and non-training software verification allowed.
- AWS maximum $100 credits; planned $70 compute/$10 storage and transfer/$20 reserve.
- Preserve source templates, legacy models, historical runs, and pre-existing working changes.
- Never attribute legacy metrics to the proposed hybrid.

## Rulings
- Work in the existing non-main development checkout: it contains extensive uncommitted implementation needed by this plan. Do not stash, reset, or create a clean checkout that omits that work. Snapshot touched source files before changes. No unrelated commits.
- Deliver local DOCX/PPTX as explicitly requested. Native Office rendering is a fallback if the packaged renderer cannot run on this Windows host.
- Unconfirmed faculty designations, HOD, signatures, and contributions remain blank or marked for team confirmation.

## Progress
- Templates, prior metrics, source architecture and identity sheet inspected.
- AWS cloud training launched; checkpointed independent experiment services active (details below).
- Submission artifacts complete and verified.

## Task 1: Phase-I submission complete
- 33-page report, 15 references, five chapters, native front matter and correct team metadata written to submission/STAR_TGN_Phase_I_Report.docx. PDF companion also saved.
- 11-slide editable deck with speaker notes and native architecture shapes written to submission/STAR_TGN_External_Review.pptx.
- All report pages and slides rendered and visually inspected. Original SHA-256 values unchanged; no sample project/name placeholders remain.
- Ruling: bundled DOCX renderer cannot find LibreOffice on this Windows host. Used installed Microsoft Word COM PDF export and bundled Poppler for verification.
- Ruling: bundled PPTX file-path importer lacks @oai/granola/node. Verified identical PPTX bytes through PresentationFile.importPptx instead; package/layout/font checks run by the prescribed finalizer.
- Official declarations are unsigned and marked for departmental/team verification. Plagiarism certificate and contribution fields remain explicitly unfilled.

## Task 2: authentication hybrid and cloud preflight in progress
- AWS authenticated. us-east-1 G/VT on-demand and spot GPU quotas are zero; CPU worker launched.
- Implement versioned code without changing legacy model behavior; compare frozen experts against exact averaging control.
- Ruling: local tests may verify arithmetic, gradients and replay with fixed/untrained weights; no optimizer steps, fit calls, data generation or experiment preprocessing locally. Training/integration tests will run in cloud.
- Cloud instance launched: i-0b1e9ffd5fb22c555, c7i.2xlarge, us-east-1, 2026-11-06 05:03:36 UTC. Existing latmove-worker instance role; source/artifacts confined to s3://mlcha-2026-908768512420/latmove/star-v3-20261106/.
- Actual AWS Pricing API quote: $0.357/hour. First worker hard limit 6 hours = $2.142 compute, plus bounded 40 GB gp3/public-IP costs. Instance-initiated shutdown terminates instance and deletes its encrypted root volume.
- Free Tier account API reports $120.70 remaining credits on active paid plan. Detailed Billing GetCredits denies IAM access; balance is independently returned by GetAccountPlanState. EC2 eligibility checked against AWS Free Tier documentation. Project cap remains $100.
- Local tests: nine hybrid/state checks passed, then six flow/protocol checks passed, registry test red-to-green. Cloud training verification queued; no local optimizer steps.

## Cloud handoff, 6 November 2026
- Instance i-0b1e9ffd5fb22c555 runs independently of this window. Six-hour timer was installed at bootstrap; expected termination approximately 16:35 IST. User asked when they can close the window and return; target check-back 17:00 IST, progress rather than a promised completed matrix.
- Real optimizer training, interrupted optimizer replay, frozen expert identities, checkpoint load, causal completed-flow preprocessing, all baseline adapters and end-to-end hybrid/mean artifact generation verified in AWS: 20 passed, 1 Windows-only test skipped. Official pinned TGN included in v4 verification; SSM command c54a1893-403f-4dce-b03a-e70a1b1bdeae succeeded.
- Independent synthetic systemd service launched via SSM command 8f4a4fb1-5a08-4f5f-bdaa-7cdb760da3ac. Full LANL scan runs in the primary queue. Both write logs/checkpoints under /opt/star-v3/results and synchronize to the isolated S3 prefix every minute.
- Ruling: CPU instance uses available Standard quota because both GPU quotas are zero. Full comparisons may require several bounded, resumed sessions; no completion time or ranking is promised.
- Ruling: the official TGN reference remains unmodified in third_party/tgn at commit d55bbe678acabb9fc3879c408fd1f2e15919667c. The adapter uses the full host roster solely to allocate zero-feature memory slots and strict-past edge queries. Disclose this protocol adaptation. Static GraphSAGE and pair rarity are structural controls and do not consume flow attributes.
- Authentication/flow preprocessing is guarded by the positive-coverage audit. Failed coverage blocks dependent experiments; it never silently changes time windows.
- Added v3 files preserve legacy scorers, results and manuscript. Existing registry/hyperparameter files were backed up under .build/before-hybrid before edits.
- Still outstanding: complete all five-seed experiments, paired/scenario uncertainty regeneration, full API/dashboard integration, final whole-change independent review, and measured IEEE manuscript/PDF. Do not label these complete during the cloud handoff.
- Final handoff verification: v5 cloud suite 20 passed, 1 skipped (SSM 1054fa13-cfef-4b49-b74e-8318ec72476a). Synthetic service active and real epoch logs present in S3. All remaining main job JSON definitions uploaded and listed. Confirmed termination timer 2026-11-06 11:03:52 UTC = 16:33:52 IST; EC2 instance-initiated shutdown behavior is terminate. Disk 14/38 GB used, 25 GB available at handoff.
- Synthetic training uses pinned v4 bundle SHA-256 2ad8b89fb2ac372ff0a4ef08b91fe98760dfcabd8f32a0eb7769fd908e71f459. Queued LANL jobs use v5 SHA-256 98efbf232b5624f0be1f192cda609ddb7240f088321319bbd98a996b31334bdb. Cloud-only preprocessing and training; no laptop optimizer steps.

## Evening implementation and overnight handoff, 6 November 2026

This section supersedes the earlier worker/status guidance above; the earlier entries are retained as history.

- Latest user direction: finish the remaining software, dashboard, verification and an honest paper draft by 23:00 IST; let AWS continue overnight, then review in the morning. The user explicitly authorized a normal local computer shutdown after tonight's work is saved. Do not force applications closed or discard unsaved work. Before shutdown, record final status and pause the local heartbeat. AWS does not depend on the laptop.
- Recommended next check: 08:00 IST on 7 November. This is a progress check, not a promise that the full matrix will finish overnight.
- The morning worker terminated under its bound. The replacement worker is `i-0a06679a23c9a89b1`, `c7i.2xlarge`, `us-east-1`, launched 21:37:48 IST. The verified hard termination timer is **07:38:06 IST on 7 November** (02:08:06 UTC). It uses an encrypted 60 GiB gp3 root disk with deletion on termination, IMDSv2, the existing instance role, and no new ingress rules. No replacement instances are launched automatically.
- Launch price was rechecked at USD 0.357/hour. The ten-hour worker has a compute ceiling of approximately USD 3.57, plus storage, public IPv4 and S3 charges. The Free Tier API showed USD 120.69 credit balance at launch; billing may lag. The project allocation remains USD 70 compute, USD 10 storage/transfer and USD 20 reserve.
- The main queue runs under cloud-init as `queue_worker.py`; there is no `star-worker.service`. `star-synthetic.service` handles AuthChain, and `star-analysis.service` regenerates completed prediction evidence. All use the isolated project S3 prefix. A process/service status must be checked against the correct execution mechanism.
- The 07:38:06 IST hard timer is a latest bound. The normal 35,400-second queue runtime and shutdown logic can terminate the worker earlier, around 07:25–07:28 IST. Do not interpret the hard timer as a guaranteed training duration.

### Completed implementation

- Added the versioned authentication hybrid with frozen graph and separate source-GRU experts, learned convex fusion, training-only empirical score references, bounded selective risk, and pre-timestamp batch commits. Legacy model implementations and historical evidence remain preserved.
- Added causal completed-flow features and explicit coverage indicators. Flow totals are joined only after completion and strictly before the authentication timestamp. The authentication-only dataset is the no-flow control; a misleading model-only no-flow alias is rejected.
- Added validation selection, resumable optimizer/checkpoint handling, exact-expert averaging controls, seeded baselines/ablations, the pinned official TGN adapter and cloud jobs. Training and experiment preprocessing remain cloud-only.
- The completed LANL preprocessing audit has 598/52/50 known positives and 100,598/100,052/250,050 selected events for train/validation/test. Both evaluation partitions exceed the predeclared 20-positive minimum. Authentication and flow preparation completed.
- Diagnosed the official reference interruption as a float32 consistency difference from computing projected memory twice with different matrix batch sizes (maximum observed difference approximately 1.14e-5). The separate integration adapter now commits the already projected tensor; it preserves the upstream assertion, equations and gradients. Vendored source and license remain unchanged. Real failing-checkpoint recovery passed in cloud. Earlier official-reference results remain marked provisional until provenance is reconciled.
- Added a standalone v3 artifact API, hash verification, component scores, flow/risk evidence and the `/hybrid` dashboard. Start with `start_hybrid.ps1` (API 8013, dashboard 3013). The pre-existing legacy result integrity failures were preserved and disclosed; v3 does not silently rewrite them.
- The dashboard compares within datasets, separates supervised results, reports available seed counts and checks both expert fingerprints for the hybrid/mean pair. Full suspected paths can be reviewed independently of the first 2,000 stream events; causal supporting evidence remains strictly earlier than the focused event. Mobile topology resizing was corrected.
- Added cloud metric regeneration, paired temporal-block/seed AP intervals, scenario/seed path intervals, and event-identity checks for cross-feature flow ablations. Saved runtime remains replay-plus-export; RSS is process memory at completion. Cached/resumed training time is not total training time.

### Verification and review

- Focused local non-training Python checks: **22 passed**. Frontend suite: **21 passed**, eight test files; TypeScript checking passed. Browser replay checks on actual saved predictions passed on desktop and mobile: advance, pause/reset, filtering, no horizontal overflow and no browser errors.
- Latest full cloud verification: **22 passed, one Windows-only guard check skipped**. SSM receipt `4df9d326-97c9-4586-a4bf-f2f9a1121df6`. These cloud checks include optimizer training, checkpoint replay and interrupted recovery; no such optimizer steps ran locally.
- A fresh final reviewer found no P0/P1 issue and three P2 issues: incomplete selected-path rendering, the ineffective no-flow alias, and a mean run verifying its own expert identity. All three were addressed and checked. The review did not certify final model ranking or the incomplete matrix.
- The first verified cloud analysis snapshot contains 368 completed run artifacts, 56 paired comparisons and 46 incomplete pairs. It regenerated metrics from prediction files and checked their hashes. Analysis snapshot counts can lag the running jobs and are not a claim that every configured run is complete.

### Measured evidence and paper status

- First new AuthChain background (`20261106`, benign-chain fraction 0.40): all 15 methods across four held-out-technique settings and five seeds are complete. Descriptive mean AP: hybrid 0.2393216, exact-expert mean 0.2364656, TGN 0.2623083. These are synthetic results, not LANL results.
- All four paired hybrid-minus-mean AP confidence intervals include zero. The small descriptive advantage is not established as reliable. The hybrid has not beaten the strongest tested baseline. Risk/path ablations do not yet show a clear aggregate benefit. Preserve these outcomes; do not tune on the inspected test and call it untouched evidence.
- At the 22:24 status check, 375 synthetic run markers and five LANL authentication run markers existed; the full second background, LANL authentication/flow comparisons and final five-seed analyses remain in progress. The current paper must not label them complete.
- The Phase-I report (33 pages) and presentation (11 editable slides) are complete. The new manuscript and supplementary protocol are in `paper/star_tgn_hybrid_v3/`, with editable LaTeX, bibliography and a saved-result table provenance manifest. They are an eight-page **partial-results draft** and a three-page supplement at the current render. The prior manuscript remains intact.
- Remaining study work: complete or explicitly account for every planned model/ablation run; reconcile official-reference provenance; regenerate final paired tables and path results; inspect operating-point behavior; update the abstract/results/conclusion from measured evidence; retain runtime, sampling, contamination and prior-exposure limitations.

### Final cloud verification, 22:32–22:33 IST

- Analysis-only bundle v9 SHA-256: `179874a4954c175435824550a39bbc70a44927925afd5c31eed12bb51d5dea7b`. SSM deployment `23f3ef71-eaec-4486-9862-bd232d2ba976` succeeded; cloud checks again passed 22 with one Windows-only skip. It adds narrow prediction-column reads, atomic analysis outputs and a bounded analysis subprocess, without restarting training or changing model/protocol configuration.
- Follow-up SSM `3f7f83b1-3b6e-40b3-bb5a-8a4e51cd69f1` confirmed 381 synthetic plus six LANL completed runs. The v9 analysis snapshot regenerated 387 runs, 56 paired comparisons and 47 incomplete pairs. Both training processes and `star-analysis-v9` remained active. Disk had 43 GiB free.
- The latest LANL head checkpoint was verified in durable S3 at 17:02:58 UTC / 22:32:58 IST. Instance shutdown behavior, encrypted 60 GiB gp3 root storage and DeleteOnTermination were confirmed. No further instances were launched.
- Measured cloud package versions, CPU, memory, kernel and Python details are saved in `cloud/star_v3/environment_snapshot/` and S3 `results/009-environment/`. No environment variables or credentials were collected. Original verification XML is in the S3 and local artifact mirrors; a JSON verification summary accompanies the packaged snapshot.
- The new analysis service is `star-analysis-v9.service`, source `/opt/star-v3/analysis-source-v9`. The older analysis service was replaced while idle. The analysis deadline is earlier than the worker deadline; a final few newly completed training runs can require metric regeneration next morning.
- Additional browser verification used a real saved legacy STAR seed-43 PassTheHash path: both edges `WS-077 → SRV-27 → SRV-02` rendered, the last event 6684 was focused directly, and the browser reported no errors. This complements the standard desktop/mobile replay checks and verifies the final review's path-rendering correction.
- Repaired night-training bundle v7 SHA-256: `8228075b2d0a851ac159fe10382b5c7a6b784665c8aedb015eb3c1cf8b444aed`. Analysis v9 is a distinct source snapshot and does not retroactively alter training provenance.

### Final document and delivery verification

- Original Word and PowerPoint template SHA-256 values were rechecked at 22:39:58 IST and match the creation receipts. The delivered slide deck matches the finalized package bytes, has 11 slides and 11 speaker-note parts. The report PDF has 33 pages. The verification receipt is `docs/implementation/STAR_TGN_DELIVERY_VERIFICATION.json`.
- A final independent paper review inspected all eight manuscript pages and all three supplementary pages. Methods, claims, formulas, completed paired intervals and table values were checked; no overlap or clipping was found. The paper remains explicitly a partial-results draft, with pending experiments disclosed.
- The release script `scripts/package_star_v3_delivery.py` creates an allowlisted source/document archive, preserves the pinned reference license and both dependency lock files, and excludes credentials, installed environments, raw datasets, model checkpoints, historical result folders, build intermediates and the original user templates. It validates ZIP CRC and every uncompressed file SHA-256 before making the final archive visible. Its external `.manifest.json` is the final package receipt.
- Entry point for the user is `submission/START_HERE.md`; all morning AWS inspection and recovery instructions are in `cloud/star_v3/HANDOFF.md`. Parent-agent shutdown handling remains separate from the saved release snapshot and must use a normal, non-forced shutdown only after local work is saved.

# Tracepoint | Major project submission

**Temporal Graph Neural Networks for Lateral Entry Attacks and Path Detection and Generalization to Unseen Attacks.** This folder contains two different deliverables: an offline workstation for reviewing suspicious activity, and a research paper testing which paths a model actually recovers. They do not depend on a cloud account, and the workstation contains no research leaderboard.

## Start here

| Goal | What to open |
| --- | --- |
| Present on this computer | Double-click [Run-Final-Project.cmd](../../Run-Final-Project.cmd). It rebuilds this submission's results if missing, then starts the archived analyst demo. |
| Present on another 64-bit Windows computer | Extract **all** of [Tracepoint-Windows-x64.zip](Tracepoint-Windows-x64.zip) to a local folder, then run **OPEN-TRACEPOINT.cmd** there. Embedded Python and dependencies included; no GPU, account or install needed for the demo. Use Ctrl+C in its console to stop. |
| Read or edit the paper | [Compiled article](Tracepoint-Paper.pdf) · [Standalone LaTeX source including bibliography, figures and supporting tables](Tracepoint-LaTeX-Source.zip). |
| Repeat the new hybrid comparison away from this project | [Standalone synthetic replication kit](Tracepoint-Synthetic-Replication.zip). It refits both path heads from supplied synthetic candidate features and checks the full score-and-queue fingerprint. Requires Python 3.11 and the three pinned packages in its README; no LANL or PyTorch download. |
| Give a short demo | [Three-minute mentor walkthrough](Mentor-walkthrough.md). It uses the archived evidence, not personal logs. |
| Preview the shipped UI | [Operations overview](screenshots/operations.png) · [Investigation of an archived alert](screenshots/case-review.png). Both screenshots are from the actual light-mode Windows app. |
| Inspect results | [Whole-path comparison](results/paths/comparison.csv) · [where candidates were lost](results/paths/waterfall.csv) · [trained two-hop ablation](results/prefix_ablation/comparison.csv) · [family breakdown](results/prefix_ablation/family_counts.csv) · [historical scorecards](results/historical/README.md). |
| Reproduce or verify | [Rebuild results](Rebuild-Results.cmd) · [output manifest](results/RESULTS-MANIFEST.json) · [final verification](verification.json) · [file fingerprints](SHA256SUMS.txt). |

## What is new, and what the results mean

The project uses timestamps and the computers involved in sign-ins to distinguish an isolated event from an ordered sequence. The original supervised temporal graph event model uses earlier messages from both endpoints. Its learned weights were fitted on LANL and a second publisher's **simulated** authentication data; the comparison includes matched history-based XGBoost, a stacked model and other controls. Logistic regression, GraphSAGE, temporal-model variants and Kev studies are indexed in the historical evidence where available; their tasks, cohorts and sampling differ. A single universal league table would misrepresent those comparisons.

1. **Generate paths before ranking them.** On passive archived data, the new method links directed, strictly earlier observations. It keeps bounded candidate continuations, and compares four scorers on identical candidates with a budget of five reviewed routes per eight-hour shift. This is ranking after the shift closes, not an online detector. The result distinguishes missing sensor evidence, a search miss, and a ranking miss. [Locked method](../../docs/phase3/path-method.md) · [path output guide](results/paths/README.md).
2. **Test the actual limit on a public site.** PicoDomain contains one published three-hop route. The stricter authentication view lacked evidence for its last two hops. TCP data contained compatible observations for all three, but the search discarded that sequence before scoring. Neither is an independently confirmed chain of malicious logon events. The two views are the same site/route, not two successful replications.
3. **Test a learned hybrid fairly.** For the separate *two-hop prefix* experiment, the two XGBoost heads train on the same 9,235 synthetic proposals (102 matching prefixes); only the second head receives two additional frozen TGNN scores. They are evaluated on a different synthetic seed and four differently tagged families, not used to fit these path heads. Both see the same 2,946 candidates for 101 completed reference incidents. At five reviews, baseline finds **0/101** exact two-hop prefixes; augmented finds **4/101**, with candidate average precision **0.2831 → 0.4147**. The other 97 are misses. One synthetic shift from the same generator is not proof of real-world generalization. The original event encoders have no certified family exclusion. [Locked configuration](../../configs/phase3/prefix-study.json).
4. **Do not confuse a prefix with a whole attack.** In a different experiment the search generated all 101 complete synthetic paths with event-ID truth; no full path reached the five-case shortlist of any of the four frozen scorers. For PicoDomain there was no complete reviewed path either. These results coexist with the prefix gain because the endpoints and models differ.
5. **Deliver an analyst workflow.** Light-mode operations overview, inbox, directed evidence timeline, missing/alternative predecessors, persistent assignment/notes/disposition and selected-case export. The archived demo includes 64 host aliases and seven archived alerts; no imaginary fresh alerts are generated to populate the screen. The private pilot starts empty, reads only finalized normalized local authentication exports and reports intake health. A rule-generated lead, an experimental score and analyst confirmation are different things.

## Run the workstation safely

The demo is the default. In the inbox search for **13438830** to see a lead with candidate predecessors, then **12428700** to see what insufficient evidence looks like. Use **Update review**, refresh, and **Export case**. The app binds to the local machine only. It does not send email, run attack tools, change firewall rules or block hosts. An internal sign-in pattern is not proof of where an intruder first entered the organization.

For an approved **private** pilot, read **PILOT-README.txt** in the extracted Windows archive. Use a dedicated local Windows account and a private, non-synced directory outside this OneDrive project; known sync roots and network locations are rejected. In Command Prompt inside the extracted app:

```bat
OPEN-PILOT.cmd --pilot-dir "%LOCALAPPDATA%\TracepointPilot" --accept-sanitized-input
```

Feed only authorized, pseudonymized authentication JSONL in the documented schema. Supply a finalized uniquely named file by a same-directory rename, not a partially written stream. The service journals accepted events, rejects, duplicates, conflicts and cursors, and distinguishes weak evidence and stale input. The live pilot exposes a named rule and its model availability honestly. It is a single-user pilot, not a network-wide collector, production SIEM, autonomous decision maker, or validated field detector. Follow the included privacy, backup and disposal instructions before involving actual site data.

## Regenerate the results (including after deleting this results folder)

Keep the **research checkout**, its pinned public/synthetic inputs, trained checkpoint bundles, and `results_final_delivery`. The folder safe to regenerate is **delivery/phase3/results**, not any of those inputs. It is not necessary to delete anything to demonstrate regeneration:

```powershell
# From the MajorProject folder, create an entirely new copy at an unused path.
.\Rebuild-Phase3.cmd --out ".build\mentor-fresh-results"
# Or regenerate the standard results folder (preserves identical existing files).
.\Rebuild-Phase3.cmd
# Verify the research tables without training or opening the dashboard.
.\Run-Final-Project.cmd --results-only
```

The build uses the project Python at `.venv\Scripts\python.exe` and a temporary project-local staging directory. It reruns the historical publication recipes (from retained predictions, metrics or checkpoints as documented per table), re-scores the original event-gated path comparisons, regenerates the independent path candidates and evaluation, refits the two prefix heads, and regenerates the source ledger. No live cloud job, new passwords or private telemetry. Existing files with different content cause an error rather than an overwrite. `RESULTS-MANIFEST.json` records every companion file's SHA-256. Two consecutive copies should match in the pinned environment. Measured workstation timing receipts are snapshots and deliberately not regenerated as deterministic scientific results.

**Environment on a different research machine:** keep the checkout and pinned research evidence together. With Python 3.11 and uv installed, run `uv sync --frozen --extra dev` for the repository and pytest, then `uv pip install --python .venv\Scripts\python.exe "PyMuPDF==2.1"` for manuscript and PDF release verification; these are optional for the portable demonstration. Paper regeneration also requires pdfLaTeX and BibTeX on PATH, with the packages listed in the standalone source README. The accepted experiments used CPython 3.11.15, NumPy 2.4.6, XGBoost 3.2.0, scikit-learn 1.9.0, Polars 1.43.2 and PyTorch 2.11.0; a CUDA build was installed on this PC but these submission analyses ran on CPU. Do not run environment installation commands over this already prepared machine to present the demo.

To inspect the main stages individually from the project root (use new destination names):

```powershell
.\.venv\Scripts\python.exe -m scripts.nov29_paths_predict --out .build\my-predictions
.\.venv\Scripts\python.exe -m scripts.nov29_paths_evaluate --predictions .build\my-predictions --out .build\my-evaluation
.\.venv\Scripts\python.exe -m scripts.phase3_prefix_study --out .build\my-prefixes
.\.venv\Scripts\python.exe -m scripts.phase3_sources --check-online
.\.venv\Scripts\python.exe -m scripts.nov29_paper --build-date 2026-11-25 --out .build\my-paper
.\.venv\Scripts\python.exe -m pytest -q tests/phase3
```

The first four commands distinguish scoring, evaluation, refitting and optional **read-only online** source verification. The full historical research rebuild requires retained artifacts in this checkout; the Windows app ZIP is not a copy of the full datasets. To compile only the standalone LaTeX source, extract it and follow its own README (pdfLaTeX → BibTeX → pdfLaTeX twice). No project dataset is necessary for that compilation.

To repeat the **engineering** check separately, run `.\.venv\Scripts\python.exe -m scripts.phase3_spool_drill --out .build\my-drill.json`. This writes fictional records to a temporary journal and then discards it. In the recorded run all 18,000 events across 64 aliases remained after restart; a preloaded batch drained in 41.985 seconds. That figure is a measurement on this machine, not a latency guarantee. The packaged browser test is separate and its readiness-display time is not an attack detection time.

To try **model scoring without writing cases**, see the [private pilot guide](../../docs/phase3-pilot.md) and the ZIP's `PILOT-README.txt`. Its explicit offline option scores a finalized authorized segment using the older auth-only TGN checkpoint. The package verification actually scored 1,100 of 1,101 synthetic records (1,000 warm-up, 100 after warm-up; one unknown), and verified no changes to the analyst case journal. This is not the multi-source research checkpoint or the trained prefix head. Use the separate replication kit to exercise the latter.

## What can and cannot be claimed

The release record lists actual pass and skip counts. On the verified Windows host, skips covered Linux/POSIX cloud training or preprocessing checks and one optional historical replay, not the required local demo, paper or prefix replication. Historical cloud runs are archived evidence rather than jobs silently started by a local rebuild.

| Claim | Evidence |
| --- | --- |
| Does the hybrid add signal on this synthetic prefix task? | Yes in this registered comparison: 4 versus 0 exact reviewed prefixes; results apply only to that endpoint and budget. |
| Does the evidence show superior detection of complete unseen real-world attacks? | No. One previously examined public range, weak host/time truth and a synthetic generator do not support that claim. |
| Can I see an engineer's review workflow and verify it locally? | Yes. [Portable browser/restart results](pilot-verification.json) and [synthetic spool backlog drill](spool-load-verification.json) are functional evidence, not an analyst usability study or prospective field trial. |
| Which sources were excluded and why? | [Eligibility ledger](results/sources/source_eligibility.csv). Published alerts, flow connections, credential attempts and confirmed logons are not interchangeable. No independent private customer site was supplied or implied. |

## Prior work, attribution and publishing

[Hopper (USENIX Security)](https://www.usenix.org/conference/usenixsecurity21/presentation/ho) motivates login-path inference under uncertainty. [MuSAR authors' repository](https://github.com/zisenXu/MuSAR) is an alert-correlation comparison in related work, not code we execute or a dataset we relabel as confirmed logins. [PicoDomain's pinned release](https://github.com/iHeartGraph/PicoDomain/tree/4581111701c78bdad42275b1b37e4e0a45ef368f) supplies a controlled public case. The LaTeX bibliography contains the formal citations. Historical research, third-party runtime wheels, datasets and pretrained third-party assets retain their original terms; sharing this major-project submission is not a blanket license to redistribute every research input or private investigation file.

Two publication options to discuss with the guide: [Computers & Security](https://computersandsecurity.org/journal-insights/) lists a subscription route with no author publication fee; [Journal of Computer Security](https://www.sagepub.com/docs/default-source/msg/submission-guidelines_-journal-of-computer-security_-sage-journals.pdf) lists no fee to submit or publish on its standard route. Optional paid open access is different. Recheck publisher terms and submission length/format when choosing a venue. This is a project submission manuscript, not an accepted paper. No journal has been contacted, and authorship, coauthor/guide approval and actual journal submission remain with the authors.

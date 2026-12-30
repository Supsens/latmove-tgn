# Frozen transfer on public authentication data

[Results by seed](runs.csv) · [Synthetic group coverage](group_coverage.csv) · [Viewer JSON](transfer.json) · [Input and output hashes](receipt.json)

The six networks are the authentication and joint variants at seeds 42, 43 and 44 from the paired LANL study. Each keeps its own original LANL vocabulary, coefficients and validation cutoff. No external labels were used for fitting, selection or threshold tuning in this replay. The project previously examined each corpus, so the comparison is retrospective. Each model scores events in increasing time, with simultaneous records excluded from one another's earlier context. State resets between sources and between independent capture clocks.

## Interpreting the results

| Population | Events | Target events | Mean AP, auth | Mean AP, joint | Tagged alerts by seed, auth / joint |
|---|---:|---:|---:|---:|---|
| LANL test | 250,050 | 50 | 0.652910 | 0.653741 | 34, 37, 34 / 34, 36, 34 |
| Synthetic enterprise test | 90,000 | 42,300 | 0.545157 | 0.522729 | 0, 0, 0 / 0, 4, 0 |
| Unraveled subset | 1,992 | 27 | 0.007328 | 0.007350 | 0, 0, 0 / 0, 0, 0 |
| RBA prefix | 200,001 | 3 | 0.000152 | 0.000135 | 0, 0, 0 / 0, 0, 0 |

The only four external tagged alerts were simulated self-loops. On Unraveled each authentication-only run flagged 235–278 events and each joint run flagged 217–276. Every flag missed the target stage. All six RBA queues were empty. Thresholds that yielded similar workloads on LANL therefore produced very different workloads on other sources.

All external inputs omit network-flow measurements. Both variants receive zeros for the four flow channels on external records and their historical messages. The joint fit therefore faces missing flow data. Its external results cannot show the effect of adding measured flow on a new network. Scores are for ranking. A threshold crossing alone does not establish a compromised host, an incident or a path.

AP uses precision at each complete score group weighted by the fraction of positives it contributes. Recall is TP/(TP+FN), F1 is 2TP/(2TP+FP+FN), and FPR is FP/(FP+TN) relative to the source's chosen reference class. Means and observed minima and maxima summarize three paired training seeds on the same events. They do not estimate sampling uncertainty or generalization across organizations. Do not pool metrics across targets.

## Public sources and mappings

* [LANL public release](https://csr.lanl.gov/data/cyber1/) supplies the source-domain comparison. We replay the enriched chronological partitions. The 200,650 earlier records supply history. The supervised target is a match to the retained red-team annotations. Unmatched records have unknown true status.
* [Synthetic Enterprise Auth Logs, Kaggle](https://www.kaggle.com/datasets/codewithdaniel1/synthetic-enterprise-auth-logs) and the [author's data card](https://github.com/codewithdaniel1/lateral-movement-detection/blob/main/docs/DATASET.md) describe the simulation. We use only the 180,000-row CSV from release 2. Days 1 through 15 warm history with 90,000 earlier events. Days 16 through 30 supply 90,000 evaluation records. Input comprises time in seconds, the two opaque endpoints, observed authentication and logon types and outcome. The target is `is_malicious`. Neither technique nor chain identity enters scoring.
* [Unraveled publisher archive](https://gitlab.com/asu22/unraveled) and [COMIDDS documentation](https://fkie-cad.github.io/COMIDDS/content/datasets/unraveled/) describe a semi-synthetic environment with stage labels. We reuse the archived subset from commit `d2ea90055d82fa448ab20588a13e3ec8bfd74816`. It includes eight SSH files and two Windows exports from one host. Four Windows files requiring a different label parser remain outside this analysis. No common clock is assumed across the nine hosts. SSH attempts use the reported source address, receiving host, unknown-vocabulary SSH authentication, RemoteInteractive logon and observed outcome. The Windows records are 4624 or 4625 with a source token and host. The target is Stage equal to Lateral Movement. Other stages can include malicious activity. Of 27 positives, four are explicit local records and 23 have unresolved hostname-versus-IP provenance, so none is an independently verified remote transition.
* [DAS Group's RBA documentation](https://github.com/das-group/rba-dataset) and [version 1.0.0 release](https://github.com/das-group/rba-dataset/releases/tag/v1.0.0) describe synthesized single-service sign-ins. We reuse the first 200,000 rows plus the final tied second. Anonymous IP tokens point to one service. Authentication is unknown, logon type maps to Network, and observed login success is available. The three positives are account takeover labels. The attack-IP proxy is excluded.

## Synthetic chain audit

The archived publisher ledger was originally matched against all 180,000 canonical records. We verify all directed test members by event ID and timestamp after making the predictions. Of 42,300 positive rows in 10,680 test groups, 8,883 are self-loops. Excluding these removes 43 entire groups. The remaining 33,417 directed events form 10,637 groups including 388 singletons. All six models flagged zero directed positives, so none flagged the first, any or all directed members of a group. Each of the 10,249 multi-event groups contains at least one point where the next source differs from the previous destination. There are no continuous multi-hop reference paths under this definition. Exact path recall is undefined.

## Reproduction

Run `python verify.py` here with Python 3.11 or later. This checks the compact files' SHA-256 values and independently reconstructs AP and all event outcomes from [rank bitmaps](ranks.json.gz). In descending-score order, each run has one bit per record for its target, its end-of-score-group marker and its frozen decision. No host identities, account names, timestamps or raw scores are included. The verifier also checks seed summaries, fixed thresholds and group totals. Endpoint continuity requires the complete project data.

The complete replay uses the original normalized files and the pinned LANL fit outputs, with dependencies and paths in the receipt. From the project root run the following commands.

```powershell
.venv\Scripts\python.exe -B research/atlas_public/score.py --out research/atlas_public/replay
.venv\Scripts\python.exe -B -m unittest research.atlas_public.test_transfer -v
```

The script reloads the trained weights, rebuilds the local temporal histories and checks all six LANL validation and test score arrays for exact agreement. It also checks the saved decisions against the LANL validation order statistic. The external replays rely on local preprocessed inputs. They do not redownload or independently reconstruct the original publisher files.

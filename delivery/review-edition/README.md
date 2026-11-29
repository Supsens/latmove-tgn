# Tracepoint · Research review edition

**Can temporal graph scores help an analyst find the first two sign-ins of an incident in a five-case review queue?** This edition pairs a five-page study of that question with an offline workstation for investigating archived authentication records.

## Open the edition

| For the review | What to open |
| --- | --- |
| Read the study | [Tracepoint research paper](Tracepoint-Paper.pdf) |
| Run the investigation | In the extracted Windows review kit, double-click **OPEN-TRACEPOINT.cmd**. In the source project, double-click **Start-Tracepoint.cmd** at the project root. |
| Explore the experiment | Open the [review budget explorer](Review-Budget-Explorer.html) in a browser. All measurements are embedded. |
| Verify the scores | In the extracted Windows kit, double-click **VERIFY-RESULTS.cmd**. The [standalone score audit](Tracepoint-Score-Audit.zip) also runs directly with Python 3.11 or later. |
| Edit or reproduce | [Editable LaTeX and figures](Tracepoint-LaTeX-Source.zip) · [Seed-level measurements](evidence/prefix_budgets.csv) · [Paired event-ID matches](evidence/paired_prefix_diagnostics.csv) · [Research methods and rerun instructions](evidence/README.md) |

On a second Windows x64 PC, extract the **entire** review kit to a writable folder such as `C:\TracepointReview`. The workstation includes its own Python environment and opens in the default browser at `127.0.0.1:8025`. Keep its console open during the demo and press Ctrl+C there to stop it. For a different port, run `OPEN-TRACEPOINT.cmd --port 8031`. The default workspace starts with seven archived alerts, 64 anonymized hosts and 87 recorded observations. Reviews persist on that computer.

## A three-minute demonstration

1. **Trace one alert.** From **Operations overview**, choose **Open guided investigation**. In case **13438830**, select each incoming branch. C1968 reached C523 233 seconds before the C523 → C2106 trigger. C527 reached C523 99 seconds before it. The event identifiers let a reviewer check each alternative independently.
2. **Show a genuine gap.** Switch to **Case 12428700**. The same search finds no qualifying earlier observation. Choose **Open full case → Update review**, record what evidence you would request, then save. Reload the case and use **Export case** to show the saved disposition and its evidence.
3. **Change the workload.** Open the budget explorer at five reviews. Across eight new simulator draws, the history model recovered **12 of 779** exact two-event prefixes and the model with graph scores recovered **16**. Select one review to see the direction reverse, then 50 to see how much recovery costs in additional reviews. Each row compares the models on the same shift and the same reference incidents.
4. **Recheck a claim.** Run **VERIFY-RESULTS.cmd**. It recomputes the distinct-route queues, candidate average precision and exact shared or exclusive hits from the saved candidate scores and synthetic reference IDs. The expected result is **90 model/budget rows and 45 paired comparisons verified**.

## What the evidence supports

The eight draws hold the simulator rules and fitted models fixed. At the primary workload, adding graph scores improved the exact-hit count on three draws, tied on four and reduced it on one. Matching the individual event pairs revealed that the two models retrieved disjoint sets at this budget. The historical 2027 draw is reported separately. In the earlier complete-route test, all 101 complete synthetic routes entered the candidate set and none reached the five-route shortlist. The guided workstation uses a separate archived LANL sample to demonstrate how a person reviews a lead.

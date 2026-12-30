# Present Tracepoint Atlas

[Overview](README.md) · [Progress and open tasks](astra_6.3_plan.md) · [Earlier papers and releases](docs/editions.md)

## Three-minute demonstration

Open the saved [standalone HTML](delivery/atlas/Tracepoint-Atlas.html) in a current browser or double-click [Start-Atlas.cmd](Start-Atlas.cmd) on Windows. On GitHub, use **Download raw file** first. The demo works with the included evidence, even offline. The Windows archive contains an older viewer.

| Time | What to show | What to explain |
|---|---|---|
| 0:00–0:45 | Choose **Walkthrough**. On **Investigation**, select **Inspect path**. | Five simulated sign-ins produced three alerts. Only steps 3 and 4 linked. Detecting one event and recovering the entire sequence are separate outcomes. |
| 0:45–1:25 | Advance to **Path review**. Compare the queue with **Linkage only**. | A reviewer can examine a connected sequence even when only one of its steps triggered an alert. The simulation gives us the exact order to check. |
| 1:25–2:05 | In **LANL lab**, choose **Hide source history** on the tagged example. | The displayed score changes from about 0.999 to 0.383. This shows how strongly the model relies on earlier activity in this case. The score is uncalibrated. |
| 2:05–2:40 | In **Event ranking**, compare 100 and 500 reviews. | The graph retrieves more tags than the history tree at 100 reviews; the order reverses at 500. These are [selected LANL events](research/atlas_events/README.md). |
| 2:40–3:00 | Finish in **Methods** with the [Unraveled results](research/atlas_unraveled/README.md). | All six models missed the eligible tags at their frozen cutoffs. Explain what the available endpoint data allows us to infer. |

**Takeaway:** A temporal graph can help prioritize investigations. The review budget, available history and quality of the recorded endpoints all affect the result. An annotated LANL sign-in alone cannot establish an attack sequence. Use [AuthChain](research/atlas_replication/README.md) for exact simulated paths and [Service links](research/tracepoint_atlas/README.md) for benign transactions with receipts.

## Try the analyst journal

Use this optional local application to demonstrate how an analyst handles a case. From PowerShell at the repository root, run `uv sync --locked --extra dev` once on a fresh checkout. To keep practice notes separate from your default journal:

```powershell
.\Start-Tracepoint.cmd --port 8031 --db .build/mentor-practice/ops.sqlite
```

1. Open [the practice console](http://127.0.0.1:8031/). Its initial cases come from a saved replay. In **Alert inbox**, search for `13438830` and inspect the two earlier observations under **Observed two-hop context**.
2. Compare `12428700` (`C1737 → C2106`). That trigger has no qualifying predecessor. Assign the case, add a review note, save and reload to show persistence.
3. In a fresh practice database, choose **Import log → Preview five-record example → Import 5 records**. Expect five new observations and zero new alerts. Repeating the example does not duplicate the records.
4. Stop the server with `Ctrl+C`. Reusing the same database keeps your practice notes. The [workbench guide](docs/phase2/mentor-workbench.md) describes input formats, exports and storage.

Use only the bundled examples for a public demonstration. Keep private logs and journals out of Git and cloud-synced folders.

## Before sharing

- Share the standalone HTML for the current demo. A reviewer can inspect the [sample report](research/atlas_cli/example/review.md) without running a scorer.
- The [current manuscript](paper/atlas/source/main.tex) is editable LaTeX. The [previous journal PDF](delivery/journal/Tracepoint-Journal-Paper.pdf) covers an earlier study. Final Atlas submission files remain [open on the checklist](astra_6.3_plan.md).
- For the earlier Phase I presentation, use the [slides](submission/STAR_TGN_External_Review.pptx) and [presenter's guide](study-material/MajorProject_Review_Guide.pdf). For revision, see the [study roadmap](STUDY-ROADMAP.md).

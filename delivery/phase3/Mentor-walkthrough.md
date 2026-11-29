# Tracepoint mentor walkthrough · 3–4 minutes

**Before the meeting:** Extract the Windows ZIP to a local folder and run `OPEN-TRACEPOINT.cmd` to open the archived demo. Keep `Tracepoint-Paper.pdf` open at the **path-first waterfall** table. Use the archive only; no private logs or live systems are needed.

### 0:00–0:30 · Frame the problem

**Show:** The Tracepoint **Operations overview**.

**Say:** “A login alert is one event. An analyst often needs to know what happened before it and which steps are still missing. Our project asks whether we can put the right sequence in a small review queue. This screen uses an archived sample, not live monitoring.”

### 0:30–1:45 · Walk through one case and one gap

**Click:** **Alert inbox** → in **Search alerts**, enter `13438830` → open the matching row. Point to **Observed two-hop context** and the two candidate predecessor observations.

**Say:** “Each row links a possible earlier observation to this alert. They’re alternatives, not two confirmed steps. The evidence IDs let someone else check the connection. The initial access is still unknown.”

**Click:** Back to **Alert inbox**, search `12428700`, and open the row. Show **No qualifying predecessor**. Click **Update review**, select **In review**, set assignee to “Demo analyst,” write “Needs corroboration,” and click **Save review**. Refresh to show the note persists, then click **Export case**.

**Say:** “This case has no qualifying earlier observation. That’s a gap, not proof nothing happened. I’m recording what needs checking, and exporting just this case.”

### 1:45–3:00 · Separate search from ranking

**Show:** The paper’s path-first waterfall. Point to the two PicoDomain rows, then AuthChain.

**Say:** “The first two rows are the same public case, viewed through two kinds of evidence. Authentication records aligned with the first hop but not the last two. TCP records aligned with all three in order, but they don’t prove a login. Our search kept a compatible two-hop start and pruned the full route before any model could rank it. On the separate synthetic control, the search did generate all 101 completed reference routes. None reached the five-case shortlist under any of the four scoring rules in that retrospective shift. So missing evidence, search pruning, and ranking are different problems.”

### 3:00–3:40 · Handle the likely objection

**Mentor:** “If none of the complete paths were reviewed, what did the neural model add?”

**Answer:** “No demonstrated complete-path advantage. In a separate synthetic test, adding graph scores to the same tree model put four correct two-hop starts into the five reviewed cases, versus none for the tree without those graph scores. That’s evidence for a limited synthetic prefix task, not full-route detection, a new external site, or live accuracy. The workstation helps review evidence; it doesn’t turn that result into a live detector.”

Evidence: [path-first results](results/paths/comparison.csv) and [TCP search diagnostic](results/paths/tcp_beam_audit.json). The paper’s matched synthetic prefix table reports the separate two-hop experiment.

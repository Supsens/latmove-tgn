# Tracepoint · Mentor handoff

Extract **this entire ZIP** to a local folder before opening any of its files. The three activities below are independent: you can read the paper or inspect results without running the app.

| To… | Open… |
| --- | --- |
| Give the Windows demo | Extract **all of** [Tracepoint-Windows-x64.zip](phase3/Tracepoint-Windows-x64.zip) to its own local directory on a 64-bit Windows PC. Inside that directory double-click **OPEN-TRACEPOINT.cmd**. It uses an embedded runtime and archived evidence; no accounts, GPU, personal logs, or network connection required. Stop it with Ctrl+C in its console. The [mentor walkthrough](phase3/Mentor-walkthrough.md) guides a three-minute presentation. |
| Read or edit the paper | Open [the paper (PDF)](phase3/Tracepoint-Paper.pdf). For the editable manuscript, extract [the standalone LaTeX source ZIP](phase3/Tracepoint-LaTeX-Source.zip) separately and follow its README. |
| Inspect the research results | See [whole-path rankings](phase3/results/paths/comparison.csv), [where candidates were lost](phase3/results/paths/waterfall.csv), and the [two-hop comparison](phase3/results/prefix_ablation/comparison.csv). |
| Independently repeat one result | Extract [the synthetic replication ZIP](phase3/Tracepoint-Synthetic-Replication.zip), then follow **its README** using Python 3.11 and its pinned dependencies. It refits the two path heads from the included synthetic candidate features and checks the prediction fingerprint; it does not retrain the original graph encoders. |

**What this demonstrates:** the graph-augmented model recovered 4 of 101 synthetic **two-hop prefixes** at five reviews, versus 0 for its comparator. In the separate **whole-path** test, no complete route reached the five-case shortlist. This is a research prototype with an archived analyst walkthrough, not a production detector or a prospective field trial.

[Release guide](phase3/README.md) · [Verification record](phase3/verification.json) · [Release file checksums](phase3/SHA256SUMS.txt)

**Keep this distinction:** this presentation archive includes the portable app, paper, standalone synthetic replication, published tables and verification receipts. It intentionally excludes the historical checkout, raw data and training checkpoints. The full-results regeneration commands and checkout-relative links in the detailed guides require that separate, retained project checkout; they do not run from this archive.

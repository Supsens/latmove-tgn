# Verify the paper's measurements

The complete Windows review kit includes a double-click `VERIFY-RESULTS.cmd` launcher and its own Python. On another computer with Python 3.11 or later, run `python Tracepoint-Score-Audit.zip` directly, or extract this archive and run the following command in the extracted folder. It uses the Python standard library and runs offline.

```text
python verify_scores.py
```

The program reads the retained per-candidate scores, reconstructs each shift's distinct-route queue, checks the archived score and queue fingerprints, and then joins the synthetic reference pairs. It independently computes candidate average precision with tied scores, exact matches at each of the five budgets, and which prefixes appeared in each model's queue. A successful run verifies 90 model/budget rows and 45 paired comparisons.

`inputs/` contains two CSV files for each of nine seeds. The scores file has the candidate identifier, a digest for the directed host route, the shift, both event identifiers and the two frozen scores. The references file identifies the first two events of eligible completed simulated incidents. All observations in this archive come from AuthChain simulation. Seed 2027 is the historical check. The replication results use seeds 2028 through 2035.

This audit starts at saved model predictions. To regenerate the simulated event streams and run the frozen models themselves, use the full project's `scripts.review_prefix_replication` module. The provenance receipt lists its input and model digests.

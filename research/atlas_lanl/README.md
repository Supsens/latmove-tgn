# LANL event and flow audit

Run `python verify.py` here to check counts, thresholds for the five examples, historical averages and hashes using only the Python standard library. The project root supports full reconstruction using its original archived input files, Python 3.11, NumPy 2.4.6 and Polars 1.43.2.

```powershell
.venv\Scripts\python.exe -B research/atlas_lanl/audit.py --out research/atlas_lanl/replay
.venv\Scripts\python.exe -B -m unittest research.atlas_lanl.test_lanl -v
```

## Later chronological test

[Model decisions](models.csv) use the same 250,050 retained events with 50 tag matches. A single run per method is reported (seed 42). Each model's validation scores determine the cutoff at a target of 1,000 per million. The 100th score among 100,052 validation events is admitted unless its tie group exceeds the allowance. In that case the entire tie group is excluded. Cutoffs remain frozen on test. [Viewer data](audit.json) includes five deliberately chosen examples, identified by their zero-based LANL LogOn ordinals. Each includes at most five strictly earlier test observations touching either endpoint. They provide context and supply no causal attribution.

The first five arms use 11 authentication fields and 22 historical flow inputs. For each directed host pair, the three overlapping windows contain flows that ended at or after the start and strictly before the authentication second. Each window encodes count, packets, bytes, summed duration, TCP share, UDP share and presence. A separate field denotes availability of the flow source. The retained archive has window aggregates, so individual flow completion times cannot be recovered. The two authentication-only arms do not consume these flows. A displayed prior flow does not establish why a model fired. In the 30-minute window 1,477 events have any previous flow, including zero test tags. [Coverage](coverage.csv) shows all windows.

TGN, attention TGN and GRU produce one minus the sigmoid of a link logit. Isolation Forest uses the empirical percentile of the anomaly value in the training distribution. The tree and supervised graph models produce scores learned against retained annotation labels. All are ranking signals. None establishes a calibrated incident probability.

The audit recomputes AP at complete score groups, F1 as 2TP/(2TP+FP+FN), and FPR as FP/(FP+TN). Here negatives mean rows with no matching archive annotation. Their true status is unknown. Empty queues receive zero precision and F1 by the original convention. Delay measures seconds between the first test tag and the first tagged alert, or remains missing when no tag was flagged. The interval can cross unrelated activity and does not measure incident response time.

## Earlier authentication-only comparison

[Per-seed rows](historical.csv) and [means](historical_means.csv) cover a different test panel of 100,700 events with 700 matches. The original run-level table supplies AP, recall, false alerts per million unmatched events, F1, precision and detection intervals. The script reconstructs integer counts and checks that the rates agree. It does not claim to rerun historical models. The five seeds 42–46 share one split. TGN had two seeds with a hit and median F1 zero. Static GraphSAGE had four and median F1 0.0423. No comparable static run was located in the later flow archive.

The [receipt](receipt.json) pins each source and compact result. The two historical text inputs use normalized LF line endings. The prepared LANL samples are enriched and previously examined. No result here establishes performance on a natural traffic stream.

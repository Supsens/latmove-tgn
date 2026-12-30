# Retrospective TGNN validation-pilot replication

The seed-42 CUDA pilot finished before this follow-up was specified. Keep the
exact same training and validation rows, objective, two treatments, one epoch,
hidden size 32, and learning rate 0.001. Repeat on one CPU environment with all
five seeds 42–46. Save row-level predictions for both arms. Report all per-seed
AP values and paired differences, the mean and range of differences, and the
number of positive differences. This exercise probes training-seed variability
on one previously examined validation slice. It does not substitute for the
expanded four-setting benchmark or an independent holdout.

Run from the project root with a fresh output subdirectory for each seed.

```powershell
.\.venv\Scripts\python.exe scripts/pilot_tgn_auth_features.py .build/flow-session/lanl-flow results_tgn_jev_study/reproduction/seed42 --device cpu --seed 42
```

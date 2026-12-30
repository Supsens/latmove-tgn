# Supervised logistic regression on the November LANL flow benchmark

The 33-feature fit ran in a [private Kaggle CPU notebook, version 1](https://www.kaggle.com/code/supsen/latmove-logistic-lanl-s42-20261124/versions/1). The exact fit and evaluation choices are in [PROTOCOL.md](PROTOCOL.md); [kaggle_run_receipt.json](kaggle_run_receipt.json) identifies the worker and online dataset versions. `summary.json` records the fit, provenance, and test operating point; the two prediction Parquets and `SHA256SUMS` are unaltered notebook outputs. No local model fit produced these results.

The test partition has 250,050 rows and 50 labeled positives. With the cutoff frozen using 100 of 100,052 validation rows, logistic regression produced AP **0.010398**, precision **0.008417**, recall **0.32** (16/50), F1 **0.016402**, and 1,885 alerts unmatched to the available labels (7,540 per million negative-labeled test rows). This is a retrospective, one-seed result on an enriched sample, not a full-stream false-positive estimate.

To inspect or reproduce the 33-feature launch, use `kaggle_full/run.ipynb` with the dataset versions listed in `kaggle_full/kernel-metadata.json`. The notebook embeds the exact runner and protocol bytes. From the project root, the focused verification below only reads the already-downloaded results:

```powershell
.venv/Scripts/python.exe -m pytest -q results_tgn_jev_study/logistic_lanl_detection/test_logistic_lanl_detection.py
```

The [separate private matched-information job, version 2](https://www.kaggle.com/code/supsen/latmove-kev-matched-logistic-20261124/versions/2) used the original pilot's 11 inputs and 256 balanced training rows. It reproduced all 104 reference probabilities to within 2.22e-16, then scored the same full test cohort. It produced AP 0.032649, precision 0.041736, recall 0.50 (25/50), F1 0.077042, and 574 alerts unmatched to available labels (2,296 per million negative-labeled rows). The notebook is in `kaggle_matched_v2/` and verified online files are in `kaggle_matched_download_v2/`. Its first submission stopped before fitting because the mounted outer portable package did not match the expected v4 hash. Version 2 used the original online v3 package and verified the exact same prepared member hashes.

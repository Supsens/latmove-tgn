# AuthChain holdout of observable authentication pairs

**Withholding a pair had different effects across simulations.** Against an hourly volume control, pooled TGN event F1 fell from .290 to .202 on v1 and rose from .211 to .216 on v2. The small v2 difference hides turnover. Of 122 path replays flagged by the control, 73 remained flagged, 49 lost their alert and 52 previously missed replays gained an alert. Neither model flagged every edge of a single target path under either removal protocol.

## Paired experiment

The [design](DESIGN.md) was written after inspecting the existing benchmark and covariates, before these refits. All four future family names are absent during development. Each fold additionally removes one joint input value from training and validation, including benign traffic. The folds pair Network logon with Kerberos, NTLM or Negotiate. Full retains every row. Volume removes the same count of Network events each hour as withheld, sampling across authentication types without labels.

Both models replay **all** test rows in order. The TGN updates memory and both update feature history only after scoring each timestamp. Both freeze weights and use their own past validation cutoff targeting at most 50,000 alerts per million. Six TGN rules excluded a boundary tie, leaving 25–65 validation alerts versus allowed counts of 40–66 across those rules. Test workloads varied. XGBoost alone received training labels.

### Target pairs pooled across folds

The table pools disjoint target rows, including negatives, after scoring the mixed stream. Each seed contributes 681 rows on v1 (446 positive) or 803 on v2 (408 positive) and 120 reference paths. Each removal arm combines three different fitted detectors per seed. AP averages the nine pair-by-seed APs. F1 and FPR pool counts, with FPR measured among negatives. Path columns count replays out of 360. Delay is median seconds from path start to first correct alert among hits only. Adjacent requires consecutive true edges in one returned path. Exact requires the full ordered sequence.

| Fixture | Model | Development | Mean AP | F1 | FPR | Any hit | Delay (s) | Adjacent | Exact |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| v1 | TGN | full | .818 | .260 | .0496 | 159 | 26 | 22 | 1 |
| v1 | TGN | volume | .758 | .290 | .0780 | 188 | 0 | 22 | 0 |
| v1 | TGN | withheld | .768 | .202 | .0582 | 117 | 0 | 13 | 0 |
| v1 | XGBoost | full | .760 | .109 | .0213 | 63 | 105 | 6 | 0 |
| v1 | XGBoost | volume | .775 | .113 | .0128 | 75 | 183 | 3 | 0 |
| v1 | XGBoost | withheld | .752 | .022 | .0000 | 12 | 52 | 3 | 0 |
| v2 | TGN | full | .652 | .193 | .0405 | 110 | 107.5 | 16 | 1 |
| v2 | TGN | volume | .630 | .211 | .0608 | 122 | 0 | 15 | 0 |
| v2 | TGN | withheld | .664 | .216 | .0489 | 125 | 69 | 13 | 0 |
| v2 | XGBoost | full | .649 | .120 | .0405 | 75 | 127 | 6 | 0 |
| v2 | XGBoost | volume | .618 | .078 | .0253 | 36 | 202.5 | 9 | 0 |
| v2 | XGBoost | withheld | .650 | .075 | .0076 | 39 | 0 | 6 | 0 |

* For Kerberos/Network, withholding versus volume changed TGN F1 by −.201 on v1 and +.036 on v2. Each direction held at all three seeds. Training positives were 344 versus 348 and 349 versus 345. Other folds differed more in class balance. The control also changes which hosts interact and which path segments remain.
* In the withheld arm the TGN flagged 67 and 71 distinct paths in at least one seed, and 16 and 15 in all seeds. XGBoost test score vectors repeated across seeds within each fit condition. All of its withheld target hits came from Negotiate/Network, a pair with only benign development rows in full. Even AP .816 on v1 Kerberos/Network produced no target alerts at the frozen cutoff. That slice was 75% positive.
* All marginal categories and test hosts occurred in retained training. The first positive for each pair followed 7, 9 and 3 earlier benign pair events on v1, and 13, 13 and 13 on v2, in fold order above. The simulations test joint-value absence in development with subsequent online exposure. They supply no tagged first encounters and establish no deployment generalization.

## Audit and reproduction

[Summary](results/summary.csv) and [seed results](results/seeds.csv) separate full-stream `mixed`, single-pair `target` and cross-fold `pooled` scopes. [Paired differences](results/paired.csv) subtract the named comparator. [Support](results/support.csv), [earlier test exposures](results/exposure.csv) and [rules](results/rules.csv) show retained class counts, exposure bands, validation ties and pair score maxima. Blank rates and delays are undefined.

[Stability](results/stability.csv) compares against the archived family checkpoints. All six fresh full TGN fits match their archived development identifiers, scaling and architecture, but their weight digests and validation cutoffs differ. The cause is unresolved. A repeat of the fresh v1 seed-42 fit reproduced both model records byte for byte. Keep these CPU refits separate from the [archived family replays](../atlas_families/README.md).

Run `python -B verify.py` and `python -B test_novelty.py` here with Python 3.11+. The standard-library checks rebuild the histories, numeric features, validation rules, alert paths and tables using the [compressed ledger](results/ledger.json.gz). It contains synthetic CSV inputs, score vectors, rules, ordered predictions and provenance. These checks do not refit weights.

For a fresh CPU reproduction from the full workspace, use new output directories. The stability comparison requires the retained checkpoints. The recorded environment used Python 3.11.15, PyTorch 2.11.0, NumPy 2.4.6, scikit-learn 1.9.0 and XGBoost 3.2.0.

```powershell
.venv\Scripts\python.exe -B research/atlas_novelty/test_inputs.py
.venv\Scripts\python.exe -B research/atlas_novelty/train.py --out .build/novelty-fits
.venv\Scripts\python.exe -B research/atlas_novelty/stability.py --fits .build/novelty-fits
.venv\Scripts\python.exe -B research/atlas_novelty/verify.py --fits .build/novelty-fits --out .build/novelty-report
```

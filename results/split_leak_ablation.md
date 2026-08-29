# Split-leak ablation

Same v2 slice, same model, same hyperparameters, seed 1337, 3 epochs.
The only difference is which split vector is used.

| | test events | test positives | base rate | PR-AUC | lift vs random | ROC-AUC | recall @thr | positives before first test negative |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **strict** | 972,660 | 75 | 0.0077% | 0.00706 | 92× | 0.929 | 0.307 | 0 |
| **legacy** | 486,438 | 212 | 0.0436% | 0.02979 | 68× | 0.826 | 0.552 | 165 |

## Reading this table

Raw PR-AUC is **4.2× higher** on the legacy split. That headline number is
the one a reader would quote, and it is not trustworthy — but it is also not purely
a leak effect, and saying so would be sloppy.

The legacy test split has a 5.7× higher base rate (0.0436% vs 0.0077%), because it
concentrates 212 of the 706 labels into half as many events. PR-AUC scales with the
base rate, so most of that gap is bookkeeping. Normalised as lift over a random
ranker the ordering **reverses**: strict 92× vs legacy 68× (strict is 1.34× better).

So the honest conclusion is narrower than 'the leak inflates results':

1. The legacy split is **invalid as a temporal protocol** regardless of its score —
   165 of its 212 test positives occur before *every* test
   negative, and training data postdates the attacks being scored. It cuts positives at
   50/70% of the label sequence but negatives at 70/85% of the event sequence, so the
   two boundaries are different wall-clock times and the test set is not a time slice.
2. Its **absolute PR-AUC is not comparable** to any strictly-split number, in either
   direction, so v1's 0.0284 cannot be compared to v2's strict result.
3. Ranking quality per unit of base rate is **not** worse under the strict protocol,
   which is the reassuring part: the model is doing real work, the old number was just
   measured against a different, easier denominator.

Single seed, one campaign — treat the lift figures as indicative, not tight estimates.
`strict_time_splits` is the only split quoted for v2.

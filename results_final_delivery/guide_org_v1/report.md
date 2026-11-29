# GUIDE addendum: incident triage in held-out organizations

Exploratory retrospective experiment on the locked, bounded publisher-order slice of `GUIDE_Train.csv`. Each arm ranked the same eligible incidents using their first alert observed in that slice. The organization holdout did not use a global forward-time split. A true-positive incident grade is the target. The evaluation reports no host-to-host path recovery or prospective detection metrics.

The scored test cohort had **8,723/45,393 positive (19.22%)** from 614 organizations. 2,124 observed test incidents lacked an eligible grade; they were scored and kept in the feature histories but were excluded from metrics and retrospective review queues.

## Cohort and history coverage

| Split | Observed | Eligible | Positive | Observed orgs | Eligible orgs | Device history | Account history | Any history |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| train | 212,419 | 210,742 | 44,175 | 3,149 | 2,988 | 2,489 | 15,103 | 17,462 |
| validation | 47,564 | 47,244 | 11,004 | 672 | 635 | 341 | 2,297 | 2,630 |
| test | 47,517 | 45,393 | 8,723 | 652 | 614 | 289 | 4,004 | 4,274 |

History counts use all observations in each split, with strictly earlier sampled incidents scoped to the same organization. They are not counts of confirmed attack links.

## Matched ranking and fixed-budget workload

Logistic regression had the highest pooled AP (0.3196).
Static neural had the highest macro AP (0.5649).
Pooled AP is primary. Macro AP weights equally the 215 held-out organizations with both classes.

The review simulation selected at most five candidates per organization per UTC eight-hour shift after the shift closed. Small queues count in the all-shift totals; competitive shifts contain more than five labeled candidates. This is not an online alert policy.

| Arm | AP | AUROC | Macro AP | All hits/reviews | All precision | All recall | Comp. hits/reviews | Comp. precision | Comp. recall |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Logistic regression | 0.3196 | 0.6544 | 0.5522 | 3,997/15,675 | 0.2550 | 0.4582 | 1,600/6,200 | 0.2581 | 0.2529 |
| Static neural | 0.2997 | 0.6554 | 0.5649 | 3,980/15,675 | 0.2539 | 0.4563 | 1,583/6,200 | 0.2553 | 0.2502 |
| Static XGBoost | 0.2914 | 0.6299 | 0.5514 | 3,964/15,675 | 0.2529 | 0.4544 | 1,567/6,200 | 0.2527 | 0.2477 |
| Temporal graph neural | 0.2846 | 0.6590 | 0.5595 | 3,968/15,675 | 0.2531 | 0.4549 | 1,571/6,200 | 0.2534 | 0.2483 |
| History XGBoost | 0.2832 | 0.6445 | 0.5442 | 3,972/15,675 | 0.2534 | 0.4553 | 1,575/6,200 | 0.2540 | 0.2490 |

Coverage: 6,318 nonempty labeled shifts. Competitive subset: 1,240 shifts, 35,918 candidates and 6,326 positives.

- **Competitive-workload reversal:** Temporal graph neural (0.2534) exceeded Static XGBoost (0.2527) in competitive precision despite having lower pooled AP.
- **Competitive-workload reversal:** History XGBoost (0.2540) exceeded Static XGBoost (0.2527) in competitive precision despite having lower pooled AP.
- **Competitive-workload reversal:** History XGBoost (0.2540) exceeded Temporal graph neural (0.2534) in competitive precision despite having lower pooled AP.

## Paired uncertainty

The 95% percentile intervals describe organization-cluster bootstrap uncertainty in pooled AP differences (500 paired draws, seed 20261125). Draws without both classes were excluded. These are descriptive, not evidence of broader transfer.

| Contrast (left minus right) | AP difference | 95% interval | Valid draws | Direction |
| --- | --- | --- | --- | --- |
| Temporal graph neural - History XGBoost | 0.0014 | [-0.03075, +0.02381] | 500/500 | Includes zero |
| Temporal graph neural - Static neural | -0.0151 | [-0.08039, +0.02806] | 500/500 | Includes zero |
| History XGBoost - Static XGBoost | -0.0082 | [-0.07854, +0.04691] | 500/500 | Includes zero |

For graph vs. history XGBoost, the paired interval includes zero; the protocol does not support a graph-superiority claim over the history tree.

## Lateral-category subset

This subset consists of incidents whose first observed alert includes the lateral movement category. AP ranks those incidents; the review counts use the already selected all-incident queue with no second budget. A true-positive grade does not confirm a lateral hop.

| Arm | Candidates | Positive | AP | Hits/reviews | Recall |
| --- | --- | --- | --- | --- | --- |
| History XGBoost | 277 | 69 | 0.7066 | 28/117 | 0.4058 |
| Logistic regression | 277 | 69 | 0.6661 | 23/108 | 0.3333 |
| Static neural | 277 | 69 | 0.7486 | 34/118 | 0.4928 |
| Static XGBoost | 277 | 69 | 0.7384 | 31/118 | 0.4493 |
| Temporal graph neural | 277 | 69 | 0.6667 | 34/122 | 0.4928 |

## Limits and provenance

The bounded slice can omit earlier alerts or later evidence. Reported timestamps are noised and there is no separate evidence availability clock. These results do not establish prospective performance, novel attack-family transfer, path reconstruction, or deployment effectiveness.

- Source rows (CSV data records): 1,000,000.
- Source: [versioned GUIDE release](https://www.kaggle.com/datasets/Microsoft/microsoft-security-incident-prediction/versions/2).
- Rows usable for observations: 1,000,000.
- Neural fit device: NVIDIA GeForce RTX 3050 Laptop GPU.
- Protocol SHA-256: `aa65cd6c8f0b8bdd6d03f64748012352f19b2a9e53e4ca4644e1bffae6ae458c`.
- Locked prediction ledger SHA-256: `be368fa03fe5553dc7f855523c86e1b417d824e94dbcfba0427febd2f38e108a`.
- Audit artifacts: [comparison](comparison.csv), [per organization](per_org.csv), [cohort](cohort.csv), [lateral subset](lateral.csv), [uncertainty](uncertainty.csv), [run receipt](receipt.json).

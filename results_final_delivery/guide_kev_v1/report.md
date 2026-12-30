# Kev on Microsoft GUIDE: unseen-organization incident triage

**Primary Kev configuration selected by validation AP:** Released Kev (transfer). Validation AP 0.2642; held-out AP 0.2204. The highest observed pooled test AP across all arms was 0.3491 (Kev + exact fields (GUIDE readout)).

One million public evidence rows; 47,517 held-out incidents scored, 45,393 with eligible verdicts from 614 organizations. 8,723 were true positive (19.22%). Ranks can tie and point differences alone do not establish superiority.

| Model | Validation AP (new arms) | Test AP | AUROC | Competitive hits/reviews |
|---|---:|---:|---:|---:|
| Kev + exact fields (GUIDE readout) | 0.2548 | 0.3491 | 0.6865 | 1,644/6,200 |
| Exact-field logistic control | 0.2573 | 0.3489 | 0.6861 | 1,638/6,200 |
| Kev + GUIDE readout | 0.2178 | 0.3408 | 0.7006 | 1,624/6,200 |
| Original hashed logistic | — | 0.3196 | 0.6544 | 1,600/6,200 |
| LANL-tuned Kev head (transfer) | 0.2188 | 0.3044 | 0.6567 | 1,539/6,200 |
| Static neural network | — | 0.2997 | 0.6554 | 1,583/6,200 |
| Static XGBoost | — | 0.2914 | 0.6299 | 1,567/6,200 |
| Temporal graph neural | — | 0.2846 | 0.6590 | 1,571/6,200 |
| History XGBoost | — | 0.2832 | 0.6445 | 1,575/6,200 |
| Released Kev (transfer) | 0.2642 | 0.2204 | 0.6129 | 1,555/6,200 |

## Is the AP difference distinguishable across sites?

Paired pooled AP differences, resampling organizations 500 times. If bounds cross zero, this evaluation does not distinguish the two models on that comparison.

| Comparison | Difference | 95% interval |
|---|---:|---:|
| Released Kev (transfer) minus Original hashed logistic | -0.0992 | [-0.2202, -0.0217] |
| Released Kev (transfer) minus Exact-field logistic control | -0.1285 | [-0.2568, -0.0504] |
| Kev + GUIDE readout minus Released Kev (transfer) | +0.1204 | [+0.0399, +0.2350] |

## Interpretation

Released and LANL-tuned refer to unchanged binary pointer heads on a new GUIDE question. The GUIDE readouts learn logistic coefficients on frozen neural features, optionally with exact structured inputs. They do not fine-tune the backbone. Compare the combined arm with the exact-field control to isolate any gain beyond preserving detector codes.

This follow-up used a previously reported test set, not a second independent cohort. The grades cover incident triage, not host-to-host paths. Pretraining overlap cannot be ruled out. Scores were expanded to one per incident. Reviewers have up to five slots per site per closed eight-hour shift. No prospective or calibration claim is made.

[Procedure and rebuild instructions](../../research/guide_kev_v1/README.md) · [Frozen score and fit receipts](receipt.json) · [Full comparison](comparison.csv) · [Intervals](kev_contrasts.csv) · [Microsoft GUIDE paper](https://arxiv.org/abs/2407.09017).

[Precision-recall curves](precision-recall.svg) · [Independent AP check](ap-audit.json).

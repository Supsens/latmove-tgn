# Verified canonical LANL ablation results

Five seeds (42-46); validation-selected primary budget 1,000/million.

| Model | Test AP mean ± SD | Recall mean | Test alerts/million mean |
|---|---:|---:|---:|
| tgn | 0.001404 ± 0.002215 | 0.036 | 38178.8 |
| tgn_no_memory | 0.000696 ± 0.000148 | 0.008 | 20382.3 |
| tgn_no_time | 0.006163 ± 0.006417 | 0.068 | 10608.3 |
| tgn_no_edge_features | 0.018521 ± 0.015503 | 0.144 | 748.7 |

## Paired AP contrasts (ablation minus base)

| Ablation | Mean difference | Marginal 95% CI | Family-wise 95% CI |
|---|---:|---|---|
| tgn_no_memory | -0.000708 | [-0.010926, 0.000769] | [-0.019323, 0.000959] |
| tgn_no_time | 0.004759 | [-0.005819, 0.017182] | [-0.013130, 0.020974] |
| tgn_no_edge_features | 0.017118 | [0.000573, 0.054266] | [-0.002268, 0.063376] |

Bonferroni percentile bounds cover the three prespecified contrasts; bootstrap coverage is approximate. Day blocks and training seeds are paired; this is one retrospectively examined, enriched LANL stream, not independent organizations. Test alert rates need not match validation budgets. Scores are anomaly ranks, not calibrated attack probabilities.

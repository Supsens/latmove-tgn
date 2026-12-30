# How much apparent precision comes from fewer competing sign-ins?

Local design dated 12 December 2026. We examined the enriched samples, selected prefixes and deletion study, but the continuous census scores are still unknown. This is a fixed-score calculation, conditional on one finite log and tags. It adds an analysis to the [continuous design](../atlas_continuous/PROTOCOL.md). No new fit, threshold or hyperparameter is selected by it.

## Fixed population

Use all 50 one-to-one test tags and every other eligible LogOn from days 21–29. Omit the two ambiguous observations only if they fall within this window, since neither could enter the original sample. Start with scores computed on uninterrupted history for each model. Sample the set of competitors uniformly without replacement, leaving the scores fixed. For case i let H be the number of tags scoring at least as high as that case. Let U be the corresponding number of eligible unmatched competitors out of N. Count the whole score tie.

If m competitors enter the review population, the number K at or above the case score has the hypergeometric distribution with parameters N, U and m. The expected AP is the average over cases of the expectation of H/(H+K). Using one common sample across cases makes those counts dependent. Linearity of expectation is sufficient. Multiplying K by N/m instead gives the prevalence-adjusted precision term H/(H+(N/m)K). Because this is convex in K and E[K] = mU/N, its expectation is at least the full-population precision term H/(H+U). The inequality can be strict even if competitors are selected uniformly and scores are fixed. This is a distinct issue from changing the model inputs when removing events from history.

## Reports

Compute the expectation numerically for 1,000, 10,000, 100,000, 250,000, 1,000,000, 5,000,000, 10,000,000, 25,000,000 and all N competitors. Keep all 15 scored models and identify the three frozen authentication fits as the main contrast. Expand about the hypergeometric mode with probability ratios. Bound each omitted tail's mass using the geometric sum with its next outward ratio. Check the bound, support, mean and full-population limit. Test against exhaustive subsets on small populations including ties, and direct numerical reference calculations on large populations. Verify that the expected raw AP is nonincreasing with the number of competitors.

At 250,000 competitors also report the actual min-hash sample's AP and its adjusted version under the same fixed scores. The inclusion rule uses a deterministic hash. The random-sampling law describes a sensitivity analysis. Its conditional expectation cannot remove history selection bias from a detector whose inputs have changed. This calculation does not assume that untagged events are genuinely benign. No row-wise confidence intervals or independent-incident assertions.

## Related methods

* [Rendle, Evaluation Metrics for Item Recommendation under Sampling](https://arxiv.org/abs/1912.02263) gives the hypergeometric rank argument for sampling without replacement in a recommendation problem.
* [Krichene and Rendle, On Sampled Metrics for Item Recommendation](https://ijcai.org/proceedings/2021/651) discuss the possible change in model order with sampled alternatives.
* [Xie and Braga-Neto, On the Bias of Precision Estimation Under Separate Sampling](https://pubmed.ncbi.nlm.nih.gov/31360060/) study prevalence correction for precision. Here the estimand is a tie-aware finite-population AP, conditional on the observed scores.

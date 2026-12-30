# Mixed-stream path reconstruction

Local design dated 12 December 2026, written before generating this study's scores. The simulations, their generator, and earlier family-specific results were already inspected. This follow-up is retrospective. There is no independent incident sample or preregistration.

## Question

Can a ranker fitted to complete development sequences recover more exact paths from all sign-ins than a shortest-gap rule or a ranking of the same proposals by event risk? Does adding frozen TGN risk improve upon otherwise identical linkage features? Report either direction for every fit. The main outcome is exact matches in 20 reviews per test timeline. The **primary model omits accounts**. The main ablation removes TGN risk from this model.

## Timeline and information

Use both original AuthChain files with their existing half-open training, validation and test intervals, ending at hours 32, 41 and 48. For each configuration and TGN seed (42–44), load the archived post-validation checkpoint. Check the four family archives for the same checkpoint and rule. Recreate the original training warm-up and validation scores using those weights. Verify the validation cutoff and final state. Fit a sequence classifier only on the complete validation timeline and its ordered references. Its event scores come from a TGN fitted only before validation. Do not use the training incident labels to fit the decoder.

For each fit, replay **one** complete chronological test containing all four held-out names and each background event once. Start from the saved state, read each tied second before updating memory, and never pass labels, path IDs or family names to the event scorer. Preserve the original validation-derived 5% event budget for the alert-only diagnostic. The sequence ranking itself is offline. It uses later evidence inside the same review interval. No real-time reconstruction or delay estimate is claimed.

For validation and test separately, enumerate every directed, host-contiguous sequence of two to five attempts with distinct hosts and strictly increasing times no more than 1,800 seconds apart. Keep subpaths and failures. Do not cap predecessors or gate on alerts. Reference matches require identical ordered event IDs. Tie order uses SHA-256 of the sequence of passive observations (time, directed endpoints and sign-in categories). Check uniqueness. Host strings and category names can establish equality, never give an ordering feature. Do not use literal identities, generator event numbers, scenario names, outcome, sequence length or absolute clock time as classifier features.

## Scores and controls

Fit ridge logistic regression with an unpenalized intercept, C = 1, balanced class weights and development-only population standardization. Standardize each column once using all validation candidates. Refit the nested variants separately, without tuning.

* **Structural** uses mean log(1 + gap in seconds), mean log(1 + count of other relay arrivals or departures strictly inside each gap) and log(1 + count of compatible one-step extensions at either end). Count extensions even for a five-edge path, respecting all host and time constraints except length.
* **Linkage** adds the fraction of adjacent pairs with the same authentication and logon types, and log(1 + count of boundary extensions matching those types on the adjacent edge).
* **Linkage + TGN** adds the maximum TGN risk and the mean log of risk, floored at 1e-12. This is the primary account-free ranker.
* **Account** adds to Linkage the adjacent fraction of equal known accounts and log(1 + count of extensions with the same known account at the boundary). **Account + TGN** also includes the two risk features. The simulator favors sameness of accounts and sign-in types.

Use the fitted linear predictor as the ordering score. Compare shorter mean gap, higher peak and geometric mean TGN risk, and two deterministic rules that prioritize chains with matching sign-in types or matching accounts, respectively, then sort by mean gap. Also compare a simple rule that first prefers completely type-consistent sequences with no same-type extension, then other consistent sequences, then the rest, with mean gap within groups. Compute the expected matches from uniform sampling of 20 candidates. For context, count references with a flagged event and references eligible for any alert-only decoder at the frozen threshold.

## Measures and limitations

Report proposals, generated references, exact hits, recall, yield and edge positions reviewed. Charge repeated positions again. In a second cost comparison take the longest prefix of each ordered list with at most 80 edge positions, stopping when the next path would exceed the limit. A separate sensitivity restricts both the candidate pool and the reference denominator to fully successful two- or three-edge sequences and uses unchanged weights and review rules. This removes failed terminals and unusually long sequences as potential advantages. The same account-free and account-aware models also run in this sensitivity.

Retain all six results and identify repeated exact hits across fits. Summaries are descriptive. Test names share generation rules and overlap training sign-in categories. No result estimates performance on a new enterprise or independently observed family. The decoder receives supervised sequence labels during development and a larger search space than the original TGN alert decoder. A gain over that decoder cannot identify the standalone contribution of the TGN.

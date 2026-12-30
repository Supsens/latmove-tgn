# Identical observations with different review labels

Local analysis plan dated 12 December 2026. Hash this file before computing the new control. The results on the original full and sparse streams are known. The replication boundary audit only grouped draws by whether a background sequence straddled hour 41. It did not change credit on a fixed stream.

## Question and inputs

Can an exact sequence ranking determine which otherwise identical observable workflows deserve review? Use the 100 existing AuthChain test suffixes, 50 per configuration, from the [frozen replication](../atlas_replication/PROTOCOL.md). Its receipt SHA-256 is `c0b51390e5307afcc1b197e911d47758dbba413fe1d17626ff9b860b99de716b`. Keep the account-free Linkage + TGN and Linkage fits at seeds 42, 43 and 44. Preserve the existing tie order, full and sparse scores, and ordered reference IDs. No new fit, simulation, threshold selection or outcome-based exclusion.

The primary outcome is exact matches in 20 proposals. The secondary outcome uses the longest ordered prefix costing at most 80 event reads with repeats charged again. Calculate each outcome separately by method and configuration. Keep all zero counts. The full and sparse comparisons must reproduce the frozen fit-level results.

## Fixed order of contrasts

1. **Full.** All 120 original reference sequences receive credit on the original timeline.
2. **Credit only.** Use the identical full timeline and ranks. Give credit only to the same one path from each of four names chosen for that draw's sparse stream. The other 116 are treated as permitted lookalike workflows **by hypothetical assignment**. This changes the evaluation question, without relabeling any observed incident. Compare realized credit with the exact conditional distribution below.
3. **Remove proposals.** Keep full scores and relative order, discard every proposal containing an event removed in the sparse stream, then reapply the budget. Require the surviving inventory to equal the sparse one. This is a retrospective membership intervention using hidden information.
4. **Refresh linkage.** Recompute timing, competition and boundary features on that sparse inventory. Keep the original full-stream TGN score for each surviving event.
5. **Sparse.** Use the original sparse ranking including recomputed temporal scores. The last two steps must coincide for Linkage alone.

The four-reference target remains fixed through steps 2–5. Report hits, recall, zero-hit fraction, reviews and reads at each step. Differences telescope in this specified order. Assignment-dependent filtering gives information to later steps. The assignment-blind ceilings apply **only** to step 2. The decomposition does not identify a unique causal effect.

## Assignment model

Condition on the full observable history, all reference boundaries and the chosen queue. Independently draw one of the 30 reference paths uniformly within each family. The rule cannot access the assignment, the random seed used to make it, or review feedback. Use the replication's frozen, publicly reproducible choices as a single realization of this hypothetical mechanism. The control does not assert this label law for the original simulator, enterprise activity or real incidents.

For family f let c_f count distinct exact references in the reviewed prefix. The number of credited paths H has probability generating function

    G(z) = product_f [(30 − c_f) + c_f z] / 30^4.

Preserve all five integer coefficients over 810,000 assignments. The conditional mean equals the total number of full reference hits divided by 30. Expected recall is that mean divided by four. The constant term gives the probability of zero hits. Report the realized count, conditional mean, recall and the full distribution. Average the three fit-specific results within a draw, then weight the 50 draws equally. An averaged probability distribution describes a randomly selected draw and fit. The assignments are shared across fits and methods within each draw. No independent fit-level inferential claim.

## Attainable bounds

Even grant the reviewer knowledge of every reference boundary and family. At 20 reviews the largest conditional mean is 20/30. A union bound gives the same upper bound for any hit. Both are attained by choosing 20 distinct references from one family. At 80 reads use each reference's actual length. For a vector of family counts the lowest possible cost is the sum of the four corresponding prefix costs in increasing length order. Over all feasible counts separately maximize total exact templates and minimize the product of family miss counts. Supply a feasible witness for each optimum. These conditional upper bounds apply to fixed or independently randomized rankings before feedback. Preserve every observed draw and both methods irrespective of results.

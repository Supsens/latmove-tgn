# Logistic and TGN score fusion: locked retrospective experiment

**Decision before calculating new fusion outcomes.** Prior baseline test aggregates are known. This is an exploratory follow-up, not a pristine external confirmation or a fitted graph backbone. Test labels never drive a model, transform, inclusion, threshold or publication decision in this experiment. Publish every declared arm.

**Goal.** Does a frozen base TGN score contribute to a supervised logistic detector, with and without an XGBoost score, on identical events? Could the resulting hybrid compete with raw XGBoost?

**Population.** Complete canonical validation/test partitions of (i) enriched LANL, 100,052/250,050 events, and (ii) independently published synthetic enterprise authentication, 18,109/90,000 events. Separate fits in each domain. Use in-domain supervised logistic (LANL 33-field, simulation conventional 11-field), frozen base TGN (not attention/ablations), and supervised XGBoost. Align and validate event ID, clock and label against canonical files and checked score references. No output from Kev is needed. Split each validation stream at index floor(2N/3), moving the boundary to the first row of that second. Prefix fits the meta-head, suffix sets the operating point. No refit. If the fit prefix lacks either class, mark unavailable; do not change the split.

**Fixed arms:** three unmodified raw baselines (LR, TGN, XGB); four logistic meta-heads with (1) LR; (2) LR + TGN; (3) LR + XGB; (4) LR + XGB + TGN. Fit exactly the same implementation: clip probabilities into [0.000001,0.999999], transform to log odds, standardize using prefix means/SD only, fit sklearn LogisticRegression(C=1, solver=lbfgs, max_iter=1000, intercept, natural class proportions, no interactions or class weights). If a weight is negative, report it rather than reversing labels or altering the model. Log coefficients and denominators. No additional weights or architectures chosen after scoring. Raw baseline AP should reproduce its archived full-test AP; operating points need not, because calibration counts change.

**Evaluation.** For each arm report AP (primary), alerts, TP, FP, precision, recall and F1 at a 1,000-per-million cap on the suffix using the project's tie-safe rule. Primary paired AP contrast: (2) minus (1); secondary: (4) minus (3). Separately compare against raw XGBoost, and report raw baselines on the same rows. For the two paired contrasts report AP per natural test day if defined, signs/count and optional descriptive paired day reweighting; not independent trials or claims of significance. A win over a matched ablation is not a win over XGBoost. Positive weights alone do not show value. Never use benchmark rankings as operational alert labels.

## Implementation and review

- [ ] Add two independent key- and hash-checked source loaders and tests; no shuffled splits, dropped keys or silently changed clocks.
- [ ] Test the common fitting/scoring implementation against chronology ties, validation-only state, altered test labels, degenerate columns, increment/threshold math and missing score columns before scoring. Store exact release identifiers and reproducible public aggregate tables; no raw events in the public release.
- [ ] Run both full comparisons, independently check the paired deltas and source baselines, and repeat in a fresh directory.
- [ ] Add results to the regenerable delivery, paper, and start guide. Keep experiment output out of Tracepoint. Reload the PDF and mentor packet after promotion.

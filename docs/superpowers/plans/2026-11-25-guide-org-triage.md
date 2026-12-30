# GUIDE incident triage implementation plan

**Goal:** Run a separate retrospective experiment with unseen organizations and a matched non-neural baseline. **Specification and pre-score decisions:** [protocol](../../../research/guide_org_v1/protocol.md).

**Architecture:** acquire an ordinal sample using an explicit column allowlist; aggregate observations without grades; replay per-site historical incidence; fit on separate organizations, seal score columns, then evaluate and publish aggregates. Python 3.11, Polars, NumPy, scikit-learn/XGBoost, CUDA PyTorch. No writes to the hand-in or prototype.

- [x] Acquisition: verified the 1,000,000-record prefix and its ten string columns; stored source and input checksums without downloading the full corpus.
- [x] Representation: tested grade isolation, future/tied observations, organization scoping, placeholders, ambiguous targets, expiry and missing history.
- [x] Modeling: trained five matched arms; no held-out labels in fitting; validation alone selected neural epochs. Both neural fits used the local RTX 3050.
- [x] Evaluation: verified AP, queue caps/ties, lateral-subgroup denominator, paired resampling and one-class cases.
- [x] Integration: published separate [results and paper addendum](../../../research/guide_org_v1/README.md); checked the source, code, predictions, re-evaluation and application suite. Sealed deliverables were not modified.

# Matched logistic control implementation plan

**Goal:** Score the full retrospective LANL validation and test partitions using the original matched-information logistic proxy fit.

**Design:** Use precisely the same 256 fit rows and 11 auth inputs as the historical Kev head pilot. Prove that each pilot request matches its designated archived row before fitting and that every one of the published validation scores reproduces to absolute tolerance `1e-10`. Freeze the 100-alert threshold on the archived validation partition; consider the archive test split retrospective, with unmatched labels of unknown actual status.

**Tasks:**

- [ ] Write and run a failing end-to-end test for historical score reproduction, exact ordered test identity, the frozen operating point, and reproducible outputs.
- [ ] Implement a CPU-only runner loading verified archives and the original training recipe, with ordered validation/test Parquets, metrics and hashes. Prevent output clobber.
- [ ] Verify, run on the pinned data, independently check outputs, and document the command and usage limits.

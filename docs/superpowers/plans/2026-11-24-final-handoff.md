# Final research and software handoff implementation plan

> **For agentic workers:** use parallel implementation, then verify every delivered artifact; do not publish or overwrite previous submissions.

**Goal:** Deliver a working offline Windows prototype, an editable 15+ page LaTeX research paper, and regenerable evidence tables for the mentor review.

**Architecture:** Keep the operational application and research evaluation physically separate. Assemble the app from an explicit source, asset and dependency inventory. Build the paper and tables only from individually identified, audited experiments.

**Tech stack:** Python 3.11 x64, SQLite/FastAPI, PyTorch CPU, local browser, private Kaggle jobs, LaTeX.

**Spec:** Existing research protocol and addendum in `docs/phase2/`, current analyst contract in `docs/phase2/mentor-workbench.md`, and the user's November 24 handoff request.

## Global constraints

Preserve prior paper packages, analyst journals, credentials and independent notebooks. Do not promote simulated labels to enterprise ground truth, report unrun methods, force a positive result, or combine distinct tasks into one ranking. No research metrics in the app.

## Review focus

1. Missing cloud result → check actual provider state, not an old status file.
2. Same name, different data or estimand → print population, split and baseline beside metrics.
3. Fresh computer → test extracted distribution against its own interpreter and CPU detector.
4. Missing or changed evidence → rebuild into an empty directory and check fingerprints.
5. Shutdown → verify saved artifacts and check for pending work; no force-close or unconditional timer.

## Deliverables and checks

- [x] `results_final_delivery/`: derived comparisons, provenance and coverage from frozen inputs; after the 25 November title clarification, two clean publication builds matched across all 35 result files, including the new path/held-out-family tables.
- [x] `paper/final/`: compiled and inspected all 29 pages, audited headline values, and rebuilt the official PDF from extracted sources with matching SHA-256.
- [x] `delivery/Tracepoint-Windows-x64.zip`: package runtime, CPU weights, replay and analyst interface; reject private data/research extras; verify the extracted case workflow and scoring with no source checkout on its import path. The checked Windows build also normalized an XML Security export, opened one rule case and recognized duplicates without saving original identifiers.
- [x] Check the complete Windows test suite and browser workflow, keeping cloud-only checks explicitly separate from actual local passes. See `.build/final-delivery-verified-suite.txt` and `delivery/prototype-verification.json`.
- [x] Delivered `START-HERE.md`, six verified artifact checksums and `delivery/FINAL-VERIFICATION.md`. Both full-stream Kev attempts stopped at their frozen numerical agreement gates; no held-out AP is claimed. Shutdown is not part of the evidence check.

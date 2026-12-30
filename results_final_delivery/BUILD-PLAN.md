# Offline Evidence Delivery Implementation Plan

**Goal:** Regenerate defensible comparison exports in a new directory from the original experiment artifacts.

**Architecture:** Reuse pinned mentor and external scorecard verifiers. Add narrow checks for the paired Kev panel and the full retrospective flow logistic controls. Keep verified metrics, availability states, and comparability notes distinct.

**Tech stack:** Existing project Python 3.11, NumPy, Polars and scikit-learn; Windows CMD launcher.

**Constraints:** No retraining, networking, archive edits, or writes to the separately managed cloud delivery. No unavailable result becomes a numeric row. Do not treat panel AP, full-split AP, or AP at different prevalences as interchangeable.

- [x] Specify integration assertions for complete fresh output, checksum parity, exact same-row panel metrics, and prior-output preservation.
- [x] Rebuild mentor and public simulation comparisons from their checked inputs; compare CSV bytes against the archived releases.
- [x] Check the frozen panel sampling, score alignment, full-split operating points, and exact scope of every reported arm.
- [x] Export separate coverage counts and a reproducible manifest. Test the one-click launcher in two fresh destinations and compare every CSV.

Verification: two launcher runs returned exit code 0. The 14 generated CSVs were byte-identical between the fresh output directories, including eight comparisons that also matched the archived releases. The separately added time analysis reproduced all three of its CSVs and its provenance byte-for-byte. The expanded focused test run passed all 21 tests (one Starlette/httpx deprecation warning).

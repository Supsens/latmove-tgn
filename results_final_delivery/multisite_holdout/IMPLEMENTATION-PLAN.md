# Static SOC authentication fixture implementation plan

**Goal:** Freeze the independent Guzu teaching fixture as a single normalized, model-agnostic login table while rejecting mislabeled or altered input.

**Approach:** Pin the publisher commit and CSV SHA-256. Accept only that CSV's explicit login outcomes, attach the publisher's single documented campaign by origin and verify its time bounds, destination, and counts. Never treat failure as ground truth. Reject the Windows-APT candidate if its labels are not independent of detection tags and use this fixture only for a synthetic authentication transfer check.

1. Write local fixture tests for opposite-outcome labels, canonical schema/ordering, unknown source fields, malformed rows, and refusal of an unpinned input; verify the tests fail before adding the adapter.
2. Implement `normalize_rows(...)` and `build(input_csv, output_parquet)` in `normalize_guzu.py`; keep download separate, accept only pinned static bytes, and write a single Parquet file. Preserve wall time without assigning an unsupported timezone. Record license, provenance, documented capture bounds, and limitations in `README.md`.
3. Run adapter tests, normalize exactly once from the pinned upstream CSV, verify the Parquet contents and digest, and independently regenerate the file to check deterministic bytes. Do not score or read models.

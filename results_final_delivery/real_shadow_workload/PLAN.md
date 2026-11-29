# Frozen real shadow workload implementation plan

> For agentic workers: follow the bounded-input contract and verify with local synthetic unit tests before scoring.

**Goal:** Measure workload only on a fixed prefix of the public COMISET REAL university log release with a frozen detector.

**Architecture:** Read a contiguous, byte-limited HTTP range from the single archived JSON member. Keep only directed 4624/4625 events with an explicit origin and receiving host; use pseudonyms, drop incomplete boundary timestamps, and keep normalized records outside the release.

**Tech stack:** Python, standard-library ZIP/deflate/JSON/time handling, requests, Polars, frozen offline score_events.

**Spec:** The assigned real-shadow protocol: no access registration, raw identifiers, inventing missing endpoints, efficacy claims, or feedback into training.

## Constraints and review focus

- Single fixed first prefix, identified before examining content: record 15375146, member Comiset23_Real_Environment_Dataset.json; at most 32 MiB compressed data, 150 MiB uncompressed, one million complete records. Do not extend the sample to find interesting alerts.
- Never accept an unlimited 200 response. Verify response range and archive member identity; pin prefix and normalized hashes.
- Decode only complete JSON objects; distinguish missing source/destination from invalid event data. Never use an account name or substitute a controller for the source.
- Where a stream is not globally sorted, report this explicitly; do not claim even a complete time window from a bounded file prefix. Score only after deterministic chronological sorting; withhold the group containing the final record timestamp if applicable.
- Establish schema, exclusions and denominator; report only counts and workload, not false positive rate, precision, recall, lead time, or incident efficacy.

## Tasks

- [x] Verify a limited official download is possible and identify metadata fields.
- [x] Add failing focused tests in test_workload.py for input integrity, normalization, privacy, and timestamp boundaries. Implement the corresponding offline loader.
- [x] Freeze the pseudonymous normalized stream and its provenance in the private build area; run and check isolated tests.
- [x] Apply admission gate before scoring: zero eligible rows. No detector invocation, flag estimate or successful workload release; immutable aggregate intake evidence only. Do not extend the prefix.

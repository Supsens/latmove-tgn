# Dataset Protocol

## Scope

The paper configuration uses only two official files from the LANL Comprehensive, Multi-Source Cyber-Security Events collection:

- `auth.txt.gz`: authentication events;
- `redteam.txt.gz`: published red-team authentication events.

DNS, process, flow, and other sources are outside version-one scope. The controlled scenario in `data/scenarios/controlled_auth.csv` is an optional standalone protocol fixture. The production runner does not load it, and it is never merged into LANL event-level metrics.

## Acquisition

By default, `scripts/download_lanl.py` uses the direct institutional mirror at
`https://lanl.ma.ic.ac.uk/data/cyber1/`. The mirror repeats the LANL release
description, DOI, publication approval, and license. The decompressed red-team
file was verified byte-for-byte against the token-protected LANL origin.

The optional `official-token` source requests a short-lived token from
`https://csr.lanl.gov/data-fence/token` using the contact email required by LANL
and the declared academic-research purpose. The address is accepted by CLI
argument or the process-only `LANL_DOWNLOAD_EMAIL` variable. It is not placed in
the URL receipt, configuration, artifacts, results, or repository.

For each approved file, the downloader:

1. checks free disk before transfer;
2. divides the large authentication archive into bounded byte ranges;
3. records range size, archive size, and prefix size in a resume manifest;
4. verifies every `Content-Range` before accepting bytes;
5. flushes and synchronizes each part;
6. assembles parts in exact byte order while computing SHA-256;
7. verifies the final byte count and atomically publishes the archive.

After both archives are complete, `download_receipt.json` records the dataset DOI,
selected institutional source page, byte counts, and SHA-256 values. It never
contains the contact email or a short-lived LANL token URL.

The raw `.gz` archives are retained and ignored by Git. They are streamed directly; the pipeline does not require an expanded multi-gigabyte text file.

## Authentication schema

Each LANL authentication row has nine comma-separated fields:

```text
time,source_user,destination_user,source_computer,destination_computer,
authentication_type,logon_type,authentication_orientation,success_failure
```

The parser normalizes the documented categorical values and emits a directed authentication edge from source computer to destination computer. Relative seconds remain integers; they are not converted to Unix dates.

Malformed row counts are written to the preprocessing audit. Structural schema failures stop the pipeline rather than silently shifting columns.

## Exact red-team labelling

The red-team file provides exact event keys. Labels are joined one-to-one using
the documented identifying fields rather than fuzzy time windows. A unique key
enters evaluation only when it matches exactly one eligible `LogOn` row inside
the configured half-open horizon. A key that is unmatched in that evaluation
domain, or one that matches multiple indistinguishable rows, is excluded rather
than assigned arbitrary ground truth.

The published label file contains repeated identical four-field rows. These are
normalized to one event key rather than multiplying an authentication event.
The manifest records raw label rows, unique keys, and duplicate rows so the
normalization remains explicit and auditable.

The downloaded official files reconcile to 749 raw label rows, 715 unique
keys, 34 duplicate rows, 700 exact-one matches, 14 unmatched keys, and one
ambiguous key covering two authentication rows. An additional exhaustive scan
of all raw authentication rows in both orientations found no match anywhere
for those same 14 keys. The pipeline still enforces the narrower, reproducible
eligible-`LogOn`-within-horizon rule described above.

Every unambiguous matched positive is retained. Red-team timestamps do not select surrounding
benign events and do not set the scan horizon. Apart from excluding ambiguous
candidate rows before they can enter causal feature state, labels may not change
benign selection, fitted preprocessing, learned weights, hyperparameters, or
the alert threshold.

## Chronological subset

The research machine retains the official archive but runs a deterministic laptop-sized subset. The configured rules are stored in `configs/paper.yaml` and copied into each run.

Selection has three parts:

- one configured, fixed half-open horizon `[0, end_time_seconds)`;
- every unambiguous matched published red-team event, without consuming benign capacity;
- benign events whose deterministic event ID is divisible by `benign_stride`,
  subject to the configured benign-row cap for their chronological split.

This is a **deterministic enriched case-control subset**, not a prevalence-preserving
sample. Maximum row counts and benign stride make the benchmark practical
without changing causal order. Causal features are computed over the exact
selected chronological stream, so omitted events cannot influence a retained
row. The scan stops at the fixed configured horizon, independent of red-team
timestamps; any published key not matched before that boundary is counted and
excluded. `subset_manifest.json` records:

- archive fingerprints;
- exact time boundaries;
- selection rules and limits;
- feature column/version;
- split event-ID hashes;
- generated train/validation/test Parquet byte hashes;
- total, benign, and positive row counts by split;
- raw, unique, and duplicate published label-row counts;
- matched, absent, and ambiguous key counts plus excluded ambiguous auth rows;
- an output dataset identity binding the generated bytes to source,
  configuration, and feature identity without hashing the manifest itself.

The subset is a documented research subset. It must not be described as evaluation over every event in all 58 days.

## Split rules

All windows are half-open:

```text
train      = [0, train_end)
validation = [train_end, validation_end)
test       = [validation_end, end)
```

Every event with the same timestamp stays in the same split and score batch. A boundary never cuts an equal-time batch. Integration tests assert non-overlap, sorted time, and stable event hashes.

## Past-only causal features

Features are computed before the event batch is observed. They include:

- directed pair count and rarity;
- source/destination recency;
- recent source fan-out and destination fan-in;
- authentication and logon categories;
- success/failure history;
- self-loop indicator;
- time gaps and causal history sizes.

State from timestamp `t` becomes visible only after all events at `t` have been featurized. Training-only vocabularies/scalers prevent validation or test categories from changing fitted preprocessing.

## Optional controlled-scenario assets

LANL gives event positives but not full multi-hop path truth or attack-family
labels. The tracked scenario fixture supplies ordered, connected, directional
paths across several techniques so the standalone adapter and metric contracts
can be tested without inventing LANL labels.

`run_project.ps1` and the production experiment matrix do not invoke
`ScenarioAdapter`; therefore no controlled-scenario or held-out-technique metric
is part of generated paper results. The code and fixtures are retained as
optional future protocol assets and must be executed and validated separately
before supporting any claim.

## Audit and failure conditions

Preprocessing stops on:

- a missing archive or label file;
- a malformed required schema;
- inconsistent red-team reconciliation counts;
- split overlap;
- out-of-order timestamps;
- a labelled event excluded by selection;
- non-deterministic output fingerprints.

The generated audit and subset manifest are research evidence and should be archived with the paper run.

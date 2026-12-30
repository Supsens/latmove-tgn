# A complete LANL authentication stream for a pre-campaign evaluation

This extractor prepares every `LogOn` from the [official LANL release](https://csr.lanl.gov/data/cyber1/) for a separate, authentication-only evaluation. It reads through compressed EOF, keeps every orientation-matching row in source order and retains any short final day. It produces a private feature stream and a separate public count and annotation audit. It does no model fitting or prediction.

**Engineering status.** The two-block pilot and local tests passed. The pilot is a prefix with an incomplete category dictionary. It supplies no estimate of full-release performance or final population size. Only an extraction that verifies both complete archives, the earlier 450,700 observations, 700 tag identities and all reference counts can publish a full inventory.

## Design

The [local specification](design.json) records the known earlier results and input hashes. [Larroche, section 4.2](https://superviz.inria.fr/assets/pdf/anubis26/ESORICS_2026_paper_1002.pdf#page=9) recommends evaluating all remote LogOn events after the first 41 hours and including the remainder of the release. Here **remote** means unequal source and destination host tokens. Every self-loop remains in the feature stream. No account, outcome or authentication package is sampled out. The first 41 hours are divided into 32 hours for fitting and nine hours for calibration. The four time windows use elapsed seconds in half-open intervals.

| Private and public key | Seconds | Interpretation |
|---|---|---|
| `fit` | [0, 115200) | Learn category codes and supply the fitting history |
| `calibration` | [115200, 147600) | Remaining pre-campaign observations |
| `early` | [147600, 2592000) | Start of evaluation through day 29 |
| `tail` | [2592000, EOF] | Day 30 onwards, including the final second |

Day numbers are zero-based, using integer division by 86,400. Each period reports all, remote, failures and counts with out-of-vocabulary authentication and logon codes. `first_id`, `first_tick` and `last_tick` are null for empty intervals. We report both daily counts and counts by period because a day can contain more than one period. The archive's failed logins are already subject to the publisher's successful-user inclusion rule. Completeness here is relative to that release.

### Feature and audit separation

1. Verify the SHA-256 of the complete compressed authentication and red-team archives. Use 32 MiB decompressed blocks extended to the next line boundary. Check chronological order inside and between blocks. Read a short prefix pass to learn the dictionaries from strictly earlier fitting events, then restart at the beginning to encode all rows.
2. Match the [project parser](../../src/latmove_tgn/data/lanl_parser.py) by trimming fields, selecting `LogOn` and accepting `Success`, `Fail` and `Failure`. The two failure spellings map to one failure bit. Introduce a zero-based global ordinal only after the orientation filter. Keep duplicates, failures, local events and all account types.
3. Strip and lowercase the authentication and logon categories. Their separate fitting vocabularies use lexical order and one-based codes. Unseen values map to zero even when first seen exactly at 115,200. Host codes start at zero in order of first incidence, source before destination within a row. A later host receives a new code. Host codes support equality and indexing. They do not supply numerical magnitudes to a detector.
4. The annotation audit uses the stripped source account, second and ordered host pair only to locate exact red-team matches. Source accounts never enter the encoder, feature files or public inventory. A separate read-only check compares the passive fields of every shared ordinal to the hash-pinned earlier sample. Neither the reference sample nor the annotation file can choose which observations update history.
5. The known reference has 749 published annotation rows, 715 distinct keys and 700 one-to-one LogOn matches. Fourteen keys have no match. One key has two possible rows. Both possible rows stay in the feature stream. Neither receives a unique annotation. The 700 reference tags span four source tokens and 295 destination tokens from second 150,885 to 2,557,047. The verifier checks a precomputed digest of their ordered ordinals, timestamps and directed endpoint equality relationships after renumbering endpoints in order of first tagged appearance. The first three historical spans must contain 101,469,323, 47,686,891 and 66,599,593 LogOn rows on days 0–13, 14–20 and 21–29.
6. Source coverage is descriptive and retrospective. The feature pass counts **every** source in each window before the audit identifies the four sources with tags. Published frequency histograms omit all other source keys. Counts of earlier activity by those four sources belong to the audit only. An unmatched authentication has unknown incident status.

## Full local extraction

From the project root, use a verified local pair of complete archives and fresh private scratch outside the repository. The annotation archive defaults to the sibling `redteam.txt.gz`. Use `--annotations PATH` if it is elsewhere. The commands below assume the completed downloads are under the indicated temporary data directory. The extractor performs no downloads.

```powershell
$data = Join-Path $env:TEMP 'tracepoint-atlas-data-20261212'
$scratch = Join-Path $env:TEMP ("tracepoint-atlas-horizon-" + [guid]::NewGuid())
.venv\Scripts\python.exe -B research/atlas_horizon/horizon.py (Join-Path $data 'auth.txt.gz') $scratch --out research/atlas_horizon/results
python -B research/atlas_horizon/verify.py
```

The optional `--out` step creates a fresh public evidence directory. To publish separately from an existing, completed extraction use `python -B research/atlas_horizon/publish.py $scratch --out research/atlas_horizon/results`. To check a different evidence directory, pass `--folder PATH` to `verify.py`. The publisher rejects pilots and checks all private piece digests. No files are overwritten.

The independent standard-library verifier checks archive and design pins, the known populations, tag topology, source histograms, compact piece coverage, daily and period totals, and exact ordinal and time boundaries. The evidence consists of `inventory.json`, `pieces.json.gz`, `frequencies.json.gz` and `receipt.json`. The piece ledger contains counts, boundaries and hashes. It contains no raw observations. Verifying source authenticity, raw category mapping and individual endpoint joins again requires the original archives and project reference package.

## Scorer API

```python
from research.atlas_horizon.horizon import Stream

stream = Stream(scratch)
fit_remote = stream.info["windows"]["fit"]["remote"]
validation_remote = stream.info["windows"]["calibration"]["remote"]
for day in range(len(stream.info["days"])):
    for frame in stream.chunks(day, limit=65536):
        consume(frame)
```

The iterator checks each private Parquet digest before use. It reconstructs consecutive global `id` values from piece offsets. Batches never divide a second, even across Parquet files. A single second with more events than `limit` is returned as one oversized batch. Consumers must score all observations at a tied second before applying any of their writes and preserve their history across days. A day is only a reading boundary.

| Column | Polars type | Meaning |
|---|---|---|
| `id` | UInt32 | Contiguous global LogOn ordinal |
| `tick` | UInt32 | Release time in seconds |
| `src`, `dst` | UInt32 | Stable endpoint codes below 65,536 |
| `auth`, `logon` | UInt8 | One-based category indices, zero for unseen |
| `fail` | UInt8 | One for failure, zero for success |

`stream.names` is the private host lookup array. `stream.info["auth"]` and `stream.info["logon"]` hold the fitting category lists. Use their actual sizes, which can differ from the earlier sample vocabulary. `counts` and `remote` are per-day lists. `days` and `windows` contain summaries, and `coverage` includes counts per tag source in each period. The separate audit fields are `tags` (integer `id`, `tick`, `src`, `dst`), `unambiguous_ids` and `ambiguous_ids`. Do not feed audit fields to the detector. The iterator's frames contain just the seven columns above.

## Prefix engineering check

```powershell
$env:ATLAS_HORIZON_PREFIX = Join-Path $env:TEMP 'tracepoint-atlas-data-20261212\auth.txt.gz.segment-000.part'
$pilot = Join-Path $env:TEMP ("tracepoint-atlas-horizon-" + [guid]::NewGuid())
.venv\Scripts\python.exe -B research/atlas_horizon/horizon.py $env:ATLAS_HORIZON_PREFIX $pilot --pilot 2
.venv\Scripts\python.exe -B research/atlas_horizon/test_horizon.py -v
```

With the prefix variable omitted the tests skip only the raw two-block check. The fixtures cover the original parser, chronological ordering, new hosts, category boundaries, ambiguous labels, tied and oversized seconds, an extra short day, corrupted hashes, count reconciliation and refusal to publish a pilot.

The observed two-block prefix contained 1,039,217 raw records and 432,196 LogOn events, including 359,793 nonself events and 1,622 failures. All 432 shared rows agreed with the earlier sample. Seven batches covered seconds 1–10,629. All four window keys are present, with zero counts after the pilot. The observed run used two CPU threads, 389 MiB peak working set, 1.31 MB private scratch and 1.26 seconds for extraction excluding interpreter startup. A rough full-run planning estimate is 6–14 minutes and 1.3–2.5 GB of scratch beyond the archives. Throughput and compression can differ later in the release.

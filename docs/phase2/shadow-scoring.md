# Offline shadow scoring

This optional command scores an already-authorized authentication export with a frozen
supervised temporal graph model. It does not read Event Viewer, connect to hosts, use
the console database, send logs, or change the running Tracepoint app. A flag is a
request for human review, **not** a verified incident. Scores are not calibrated attack
probabilities.

## Try it without telemetry

From the source workspace, run `Start-Shadow-Evaluation.cmd` in a terminal. It uses the
project's existing Python environment. In a complete portable distribution that includes
`OPEN-SHADOW.cmd`, run that command instead; it uses its bundled Python. Neither command
starts the dashboard. No input, network connection or output directory is needed for the
demo. Both commands print one aggregate JSON object; no per-event files are written.

The demo uses 96 **observed** events, not generated attacks: the first 96 retained rows
of the public LANL historical training Parquet. Only the six model fields were
projected; host aliases were reassigned by first occurrence and record IDs regenerated.
The dashboard's sample case, usernames, labels and network flows are not inputs.
`artifacts/shadow/demo.jsonl` is the resulting portable projection. Its LF-normalized
SHA-256 is `13ccf5d3e78fa4b02f677b9f9ed11c1bc9bf811a7cb2439bf631eb0158a14f82`.
The test suite independently regenerates it from the source Parquet (SHA-256
`38b5833a82ebf96405b63435dadeef2c222265656d370a8ea21f2fefbd6a5f52`).
The pinned release replay scored 96 events in 34 timestamp groups and raised 0 flags.
This is a plumbing check on historical public observations, not fresh incident validation.

## Score a private file

Use only a file you are authorized to process. Pseudonymize **before** running the
command; it is not an anonymizer. Keep the mapping, adjudications and labels separate.
Choose an existing access-controlled, non-synced parent directory on a local fixed
drive, outside the OneDrive workspace, and a child name that does not exist.

```powershell
.\Start-Shadow-Evaluation.cmd C:\PrivateStudy\events.jsonl C:\PrivateStudy\run-001
```

In a shadow-enabled portable distribution use `OPEN-SHADOW.cmd` with the same arguments.
The equivalent source command is `python -B -m scripts.tracepoint_shadow_score INPUT OUTPUT`
from the project root using its Python environment. No default output directory is used.
The CLI rejects network paths, links/junctions and recognizable synced output paths;
it cannot detect every backup/sync client, remote mount or filesystem ACL. Verify that
the directories, OS account and disk protection meet your retention policy.

### Canonical JSON Lines

Use UTF-8 without a BOM, one object per line, no header, blank lines or duplicate keys.
Every row requires **exactly** these nine fields. This is a deliberately smaller
contract than the console bulk importer. Do not pass its `account` or `outcome` fields.

| Field | Allowed value |
| --- | --- |
| `event_id` | Unique opaque `e-` followed by 16–64 lowercase hexadecimal characters. |
| `stream_id` | `s-` + 16–64 lowercase hexadecimal characters; same declared acquisition stream throughout the file. |
| `clock` | `unix_s` (UTC epoch) or `relative_s` (one agreed origin); use one throughout. |
| `timestamp` | Integer seconds, 0 through 4,102,444,800 inclusive. Never milliseconds. Nondecreasing order; ties permitted. |
| `source_host`, `destination_host` | Each `h-` + 16–64 lowercase hexadecimal characters; use the same host namespace on both sides, preserving direction and self-loops. |
| `authentication_type` | Exactly one of `?`, `Kerberos`, `NTLM`, `Negotiate`, `Setuid`, `Wave`, `SSH`, `MICROSOFT_AUTHENTICATION_PACKAGE_V1_0`, `NETWARE_AUTHENTICATION_PACKAGE_V1_0`. |
| `logon_type` | Exactly one of `?`, `Network`, `Interactive`, `CachedInteractive`, `NetworkCleartext`, `RemoteInteractive`, `Batch`, `NewCredentials`, `Service`, `Unlock`. |
| `success` | Literal JSON `true` or `false`. Do not encode a missing outcome as a failure. |

Example of the syntax only:

```json
{"event_id":"e-0000000000000001","stream_id":"s-0000000000000001","clock":"relative_s","timestamp":12,"source_host":"h-1000000000000001","destination_host":"h-1000000000000002","authentication_type":"Kerberos","logon_type":"Network","success":true}
```

Use assigned, opaque IDs (or an approved, keyed pseudonymization method); the prefix and
hex pattern alone do not anonymize an identifier. Never encode the raw name, IP, account,
password, or incident label inside an ID. Maintain a consistent cross-host namespace and
deduplicate upstream. For unmapped category text use the documented unknown value `?`
and record that mapping in your **separate** acquisition protocol. Do not invent missing
hosts or outcomes. Mixing sources under a single alias or reporting a wrong clock cannot
be detected from field types alone.

Limits: one nonempty regular file, 8 MiB total, 25,000 events, 2,048 bytes per line
including its newline if present. The entire file is checked before model scoring.
Each file starts cold; history is neither persisted nor imported. Equal-time events
cannot inform each other. The next timestamp sees only earlier events from this file.
Arbitrary splitting/merging of files changes scores; document collection boundaries
and do not treat cold-start replay as warm-start study reproduction.

### Results and provenance

On success a private staging directory is published to the new output path without
replacing existing files or directories. The parent must support atomic no-replace rename.
Output contains only:

- `scores.jsonl`: one object with `event_id`, `score`, `flag` per input row in order.
- `summary.json`: event, timestamp-group and flag counts, model/metadata hashes, model
  origin, frozen threshold, comparison rule and a caution about interpretation.

The score table is still sensitive and locally linkable. Restrict or dispose of it under
your policy; do not post it with a paper or send it to a support service. A flag count
measures workload, not precision, recall or confirmed lateral movement. Those require a
separately approved, independent labeled cohort and adjudication.

The default is the study's pinned checkpoint: weights SHA-256
`78ac5a52b6a1fb9949534a91ace2f908881cda51d814bca4c59a35a9e61bf021`,
threshold **0.7659397125244141 inclusive**. Pinned metadata binds the vocabulary and
decision rule as well as the weights. The CLI normalizes CRLF/LF only for the metadata
pin and reports the raw metadata digest in the result. For an explicitly **trusted**
compatible custom checkpoint use `--bundle PATH`; the loader checks its schema,
parameters, and weights digest, but the output marks its origin as operator-supplied.
No model is downloaded and no threshold is fitted from the submitted file.

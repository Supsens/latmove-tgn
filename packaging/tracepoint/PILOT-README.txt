TRACEPOINT | PRIVATE PASSIVE PILOT

This is a local prototype, not a production monitor or a validated
incident detector. It does not collect Windows logs, talk to a sensor,
make network changes, or use a remote listener. Use a dedicated, standard
Windows account. Anyone able to access that account or the machine's
loopback could access this session. It is not a shared workstation.

1. Obtain approval for the source, transfer, local access and deletion
   date. Choose a private, non-synced directory with appropriate Windows
   permissions and disk encryption. Point the pilot at that directory
   only after checking its permissions; known synced folders, reparse
   points and network drives are rejected but arbitrary sync utilities
   cannot be discovered. Do not store it in the distribution folder.

2. Extract the entire ZIP to a local disk. From Command Prompt run:

   OPEN-PILOT.cmd --pilot-dir "%LOCALAPPDATA%\TracepointPilot" --accept-sanitized-input

   Use --port PORT if 8025 is occupied, and --no-browser for headless use.
   Close the Command Prompt with Ctrl+C before moving or copying the
   journal. OPEN-TRACEPOINT.cmd is the separate archived demo.

3. Supply only reviewed, pseudonymized UTF-8 authentication JSONL
   exports under the pilot's spool folder. No account keys, credentials,
   raw log messages, real hostnames, addresses or personal identifiers.
   Keep the pseudonym mapping separately with the authorized exporter,
   never under the spool or in analyst notes. IDs must be unique and
   stable across replays, including source/site namespace where needed.
   This is the normalized export boundary; the pilot has no source
   credentials and requires no notebook.

   Example on one line (use the appropriate observed Unix-second time):
   {"event_id":"lab-001","timestamp":1700000000,"source":"H-01","destination":"H-02","account":"U-01","protocol":"Kerberos","outcome":"success"}

   Required fields are shown above; optional logon_type is accepted.
   Use short alphanumeric host/account aliases (hyphens and underscores
   allowed), protocol labels only, and outcome success/failure/unknown.
   Use a fresh simple filename such as segment-0001.jsonl each time.
   Copy/write to segment-0001.jsonl.part under spool first, fully flush
   and close the file, then rename once to .jsonl on the same volume.
   Every record, including the last, needs a newline. Never append to,
   overwrite or reuse a published filename. You may remove a fully
   accounted segment after reconciliation and approved backup/deletion.
   Files must be <=128 MiB; records <=16 KiB. Invalid rows, duplicate
   IDs, conflicts and future observations (>5 min) are counted, not
   silently presented as valid events. Out-of-order valid rows retain
   the original timestamp and are counted separately.

4. Read source readiness at the top of the workspace or
   http://127.0.0.1:8025/api/ops/readiness on the default port. Compare
   rows_seen = delivered + duplicates + rejects + conflicts. Watermark
   is the largest delivered observation time; freshness describes time
   since a new event reached the journal, not how recent the original
   event is. A blocked or missing incomplete file must be investigated;
   a corrected never-consumed file may be published in its place. Do not
   reuse a previously accounted filename. A fresh workspace has no
   archived cases. Model unavailable means no model was loaded and no
   neural decision was made by the running workspace.

5. Rule leads are not incident confirmations. Review evidence IDs,
   observation/availability times and any strictly-earlier directed
   predecessor; missing steps and initial access remain unknown. Review
   a case, assign an analyst alias, add a sanitized note, and optionally
   export that one case. Exports omit free-text notes but still include
   pseudonyms, timestamps and dispositions: treat as private.

Retention and backup: stop the app before copying operations.sqlite and
the spool directory together to approved protected storage. The SQLite
file contains both evidence and checkpoint metadata. Restore the stopped
snapshot to another approved private directory, open with the same flags
and reconcile before resuming. Keep original source exports only as long
as authorized. There is no automated expiry or secure-erasure guarantee.
At the agreed date, stop the app and remove the journal, spool and copies
according to the data owner's policy. No network or production use is
authorized by this distribution.

OPTIONAL: RETROSPECTIVE LEGACY AUTH-ONLY SHADOW REPLAY
The offline ZIP includes the pinned legacy auth-only TGN (tgn-s42), not
the Phase 3 research path model. To score one finalized, authorized spool
segment from fresh memory without opening the workspace or creating case
records, run:

  OPEN-PILOT.cmd --pilot-dir "%LOCALAPPDATA%\TracepointPilot" --accept-sanitized-input --legacy-auth-shadow-replay segment-0001.jsonl

This separately opted-in command reports model and weight hashes,
threshold, warm-up and aggregate score counts only. It groups records
by original observation second; this is retrospective and not a live
model/queue decision. A run with fewer than 1,001 scored observations
can remain in warm-up. Flags are unadjudicated and not written to the
workstation. One segment (up to 8 MiB / 10,000 observations, at most 512
per second), closed with a newline; mixed invalid, repeated or future
records are refused. Scratch files are removed on normal command exit.
If interrupted, check the approved directory for leftover scratch
files and dispose of them under the approved retention policy.

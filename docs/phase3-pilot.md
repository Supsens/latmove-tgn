# Tracepoint private pilot — local prototype

[Pilot operator instructions](../packaging/tracepoint/PILOT-README.txt) explain opt-in,
normalized JSONL, sanitization, storage approval, rotation, backup and deletion.
Use `Start-Tracepoint-Pilot.cmd` in the checkout or `OPEN-PILOT.cmd` in the
Windows ZIP. Both require `--pilot-dir <absolute-private-path>` and
`--accept-sanitized-input`. The ZIP runs with its own Windows Python
and binds only to the IPv4 loopback socket. No source discovery, raw Windows
event collection, remote listener or administrative action is implemented.
The archived demo remains separate; the pilot starts empty.

Publish closed segments into the spool using an atomic same-volume rename.
The worker checks the file identity and records its digest before accepting it;
restores of identical content may have new filesystem identities. Per-file byte
checkpoints, counters, normalized records and projected rule leads commit in the
same SQLite transaction. Keep unique filenames and stable origin-scoped IDs.
The supported source adapter is the file format, not a bespoke Windows or
network integration. Files consume up to 256 records per poll; larger bursts
remain queued, and malformed or conflicting rows do not replace prior evidence.
Available/observed times are seconds in the case JSON; the browser formats a
readable local time. Account/host aliases, approved protocol labels and
sanitized analyst notes are the operator's responsibility.

The readiness banner is separate from process liveness: it reports a source
watermark, time of the last new accepted observation, freshness, queue,
rejects/conflicts and storage status. A genuine cold replay of the pinned
**legacy auth-only TGN** can be run separately with
`--legacy-auth-shadow-replay SEGMENT.JSONL`. It intentionally does not score
live spool traffic or insert model flags into the case inbox. The workspace
reports model unavailable and clearly labels the transparent repeated-failure
rule. Same-second evidence is unordered; earlier directed evidence is possible
context, not proof of access, movement or a common actor. Neither that rule nor
the legacy replay uses the Phase-3 research path ranking system.

## Verification and limits

Run the focused tests and clean Windows ZIP walkthrough:

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests/phase3/test_pilot_workflow.py
.\.venv\Scripts\python.exe -m scripts.verify_tracepoint_pilot
```

The [ZIP receipt](../delivery/phase3/pilot-verification.json) records the
SHA-256, clean extraction and browser checks. The browser visibility sample
measures publication to the readiness banner showing all seven generated
observations; it is not a rule-decision latency or percentile. The desktop
case has one strictly earlier candidate link; the mobile case has none.
The tests cover stopped backup/restore, inherited-demo refusal, conflict
preservation, interrupted publication, injected SQLite write rollback, stale
readiness, and persisted review with redacted case export. An actual full
disk, paced 30-minute stress test, latency percentiles, independent usability
review, and prospective field shadow are not verified here. Do not use this
prototype for unattended response or claims of incident detection.

To rebuild to a **new** ZIP from the checkout and previously installed isolated
CPU-wheel target, run `Rebuild-Tracepoint-Pilot.cmd NEW_OUTPUT_ZIP`.

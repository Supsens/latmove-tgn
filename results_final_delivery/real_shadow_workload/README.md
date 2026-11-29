# COMISET REAL: bounded authentication-stream intake audit

**Status: no eligible input; no shadow-workload measurement.** The frozen prefix contained 57,970 complete JSON records, none with `_source.event_id` 4624 or 4625. The frozen model was not invoked. Flag count, flag rate, throughput, and accuracy are **not measured**, not zero. This does **not** assert that the remaining archive lacks authentication events.

The [university publisher's COMISET record](https://zenodo.org/records/15375146) distinguishes its REAL university traffic from its laboratory attack split. Only the REAL archive was read. The [collection paper](https://doi.org/10.1016/j.dib.2025.111723) documents the recording host and original event time; Microsoft documents the [successful](https://learn.microsoft.com/en-us/windows/security/threat-protection/auditing/event-4624) and [failed](https://learn.microsoft.com/en-us/windows/security/threat-protection/auditing/event-4625) logons. The [LANL Unified Host and Network source](https://csr.lanl.gov/data/2017/) requested contact and intended-use details; no form was submitted and no gated file was accessed.

## Selection and verification

- Fixed first range of the sole member, before inspecting scores, not a random or representative sample. At most 32 MiB compressed (the requested ZIP range includes its local header), 150 MiB inflated, and one million complete newline-terminated JSON records. The inflation cap was reached; 643 trailing bytes did not form a complete line.
- SHA-256 of compressed bytes: `98de23bfb33ce592aa70b95e8e3032f5b0e1e86f7b0e8bbbe895e7c47d4588d4`. This verifies the exact observed bytes on replay, **not** the checksum of the full 31.7 GB archive. The source archive and inflated logs were processed in memory, never written to the workspace. No accounts, raw identifiers, event messages or commands are in the released audit.
- Admission: require a Microsoft security-audit 4624/4625 event, timezone-qualified original event time, explicit workstation name and recording host; reject missing values and self-logons. Do not manufacture a source from an account, controller or unrelated IP. Normalize host equality with opaque ordinals, discard first/last export-record second groups, and stable-sort the remaining rows by timestamp. Input had **6,994 backward second transitions**; this is not a complete or contiguous time window, even after sorting.
- All 57,970 were rejected at the event-ID filter, **before** endpoint and boundary filters. No other range was substituted; no machine, incident, or attack labels were inferred. This intake audit cannot support a production false-positive rate, time-to-detection estimate or evidence of prevention.

From the repository root, use the project Python environment:

```powershell
.\.venv\Scripts\python.exe -m pytest -q results_final_delivery/real_shadow_workload/test_workload.py
.\.venv\Scripts\python.exe -m results_final_delivery.real_shadow_workload.workload --expect-sha256 98de23bfb33ce592aa70b95e8e3032f5b0e1e86f7b0e8bbbe895e7c47d4588d4
```

The second command uses a bounded public network range to reproduce the evidence; the mapper and tests work offline. An equal prefix must produce the published `selection.json`. The helper for nonempty shadow inputs refuses empty data; it was not used here. No successful `real_shadow_workload_v1` release was created.

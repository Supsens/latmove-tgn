# Tracepoint: local security operations console

Tracepoint turns authentication records into cases an analyst can investigate, assign and review. The browser interface, API, SQLite case store and local detector all run on this computer. The console doesn't display academic comparisons, rebuild reports, contact cloud notebooks or perform actions on endpoints.

## Start and stop

1. Double-click [Start-Tracepoint.cmd](../../Start-Tracepoint.cmd). The older [Start-Computer-Lab.cmd](../../Start-Computer-Lab.cmd) shortcut now opens the same application. The server listens only on [127.0.0.1:8025](http://127.0.0.1:8025/); port 8024 can continue serving the previous workbench independently.
2. A browser opens when the service is accepting requests. If no browser opens, use the URL above. Keep the launcher window open during the demo; use Ctrl+C in that window to stop the server. Starting the normal launcher again reopens an already-running Tracepoint instance on the same port.
3. This checkout uses its existing `.venv`. A fresh installation requires Python 3.11/3.12 and `uv sync --frozen` from the project root; first-time dependency installation may require internet. After installation the console needs no internet, GPU, cloud account or complete LANL archive.

To create a **separate practice journal** without touching your normal cases:

```powershell
.\Start-Tracepoint.cmd --port 8031 --db .build/mentor-practice/ops.sqlite
```

## Three-minute mentor walkthrough

1. Open **Operations overview**. A fresh journal shows **7 open alerts, 0 under review, 64 observed hosts, 87 authentication events**. The complete source slice contains **72 distinct directed host pairs**. These are anonymized historical LANL observations, not live computers on this LAN. On a reused journal, counts reflect earlier analyst actions and newly submitted events.
2. Select **Alert links** in the topology, then a host and **Inspect asset**. Inspect the host's recorded authentications and linked alerts. The overview renders a readable subset; **Assets** lists the entire inventory. An edge means an observed authentication from source to destination, never an inferred attack path. A source label matters: a local host with the same name need not be the archived host.
3. Open **Alert inbox**, search for `12428700`, then open the case. It concerns `C1737 → C2106`. Identify the triggering event, preceding evidence and detector. “Day 2” is elapsed LANL time, not a made-up date. A threshold crossing is not proof of compromise. The seven initial alerts all involve the same destination.
4. Choose **Update review**. Set **In review**, enter an assignee and a short note explaining what you checked. Save, reload, and open **Activity**. The case, note and revision survive. **Escalated** and **Closed** are also available. Escalation records a decision; it does not send email, block a host or execute a response. A stale edit from a second tab gets a conflict and must reload.
5. Click **Export case**. The JSON file contains the selected alert, its linked observations and saved review history. It does not export a benchmark, the entire database or other cases' notes.

[Actual desktop overview](../../artifacts/tracepoint/overview-desktop.png) · [Case detail](../../artifacts/tracepoint/case-desktop.png) · [Mobile overview](../../artifacts/tracepoint/overview-mobile.png). These images were captured from a running instance with an independent test journal.

**Path evidence demo:** in Alert inbox, search for **13438830** and open the case. In **Observed two-hop context**, two earlier archived observations end at the source of the trigger, using distinct hosts and strictly increasing times on the same clock within one hour. Search for **12428700** to show the contrasting empty state. These are candidate observed sequences, not evidence of a common actor or initial compromise. Case export preserves the underlying record IDs for review. [Desktop path evidence](../../artifacts/tracepoint/two-hop-desktop.png) · [Mobile path evidence](../../artifacts/tracepoint/two-hop-mobile.png).

## New observations and automated intake

**Import log** is the presentation-friendly path: open the dialog, choose a small anonymized JSONL file or **Preview five-record example**, inspect the source, record count, host count and time groups, and then select **Import records**. Previewing is read-only. A receipt shows new visible observations, alerts, duplicates, warm-up scores, quarantined events and journal-only observations. After you click **Done**, the workspace switches to Local intake for visible records. The included five rows are the existing sanitized recorded authentication fixture, not LANL flags or five new incidents. Fields are mapped to the documented connector schema and timestamps truncated to whole Unix seconds. On a new practice DB they produce five warm-up observations and **zero** alerts; subsequent unchanged submissions are duplicates. Historical rows submitted after newer events may be quarantined. For large files (over 1 MiB or 2,000 observations), use the CLI below. No file is sent to any external service.

**Add event** records an anonymized local observation (source host, destination host, account alias, protocol and outcome). The browser generates an event ID; the local server stamps the receipt time. Nothing scans the network or reads OS login logs by default. Input can also come from an existing log exporter through the same API.

**Windows Event Viewer XML.** Use an existing, authorized XML export (not binary EVTX). Select it in **Import log**. The localhost-only preview endpoint accepts up to 1 MiB / 2,000 events, recognizes Microsoft Security Auditing events [4624 (success)](https://learn.microsoft.com/en-us/previous-versions/windows/it-pro/windows-10/security/threat-protection/auditing/event-4624) and [4625 (failure)](https://learn.microsoft.com/en-us/previous-versions/windows/it-pro/windows-10/security/threat-protection/auditing/event-4625), and discards unsupported records, missing endpoints/accounts, and unrelated fields. It uses the workstation name, falling back to the recorded source address; it performs no IP or directory lookup. A Windows timestamp becomes an integer UTC second, and all records in that second remain in the same group. The normalizer sorts exports from newest-first views back into chronological order.

The raw XML is sent only to this local server and processed in memory. It is not stored in the journal. A private random pseudonym key is created once in the workspace SQLite database; aliases and source IDs are stable for repeat imports into that same database, not across independent workspaces. Preview does not create observations or alerts. If the same ID arrives with contradictory contents, the normal ingestion conflict policy applies. Drop raw exports and real workspaces from all presentation packets. Local processing does not prevent a filesystem sync client from backing up a file the user chose to store there.

Aliases describe the observed identifier, not a verified physical device. A short workstation name and its fully qualified counterpart are not guessed to be the same. Missing workstation names fall back only to a valid, specified IP address; a loopback source is the logging host. The stable event ID preserves the original UTC instant to Windows' 100-nanosecond precision. Send all new rows from one second together: re-importing the same rows is safe, but a later export with previously unseen records in an already finalized second can quarantine those records.

- **Local TGN**: loads the bundled frozen checkpoint on demand and scores eligible observations using past local state. The model suppresses TGN alerts for the first 1,000 warm-up observations. Never interpret a score as a calibrated probability, or a cold-start rule alert as a TGN decision.
- **Repeated authentication failures**: a separate deterministic detector, usable from the first submission. Three failures with the same account, source and destination within five minutes open one case when the count reaches three. Simultaneous observations are counted as a group without inventing an order. All three records are linked. For a workflow test use three sample *records*, not real failed logins, and keep demo data in a practice DB.
- **Bulk intake**: supply UTF-8 JSON Lines, one object per line, in chronological order. Required fields: `event_id`, `timestamp` (integer Unix seconds), `source`, `destination`, `account`, `protocol`, `outcome` (`success`, `failure` or `unknown`). `logon_type` is optional. Use stable source IDs and pseudonyms; never send passwords. Example row (schema illustration, **not** bundled evidence):

```json
{"event_id":"connector-record-001","timestamp":1750000010,"source":"WS-01","destination":"APP-02","account":"alias-17","protocol":"Kerberos","outcome":"success"}
```

```powershell
.\.venv\Scripts\python.exe -m scripts.tracepoint_import path\to\auth.jsonl --validate-only
.\.venv\Scripts\python.exe -m scripts.tracepoint_import path\to\auth.jsonl
```

The connector targets loopback only (use `--port` for a practice instance). It pre-checks the file and its order, then sends all records sharing an original second together, up to 512 per group. It never nudges timestamps or silently splits a large group. The server validates the group before recording it. Identical retries are safe; resubmitting an existing ID with different content is a conflict. The receipt distinguishes new visible observations, duplicates, quarantined records, and other journal-only records. Unknown outcomes can appear as observed evidence without being scored.

**Timing boundary:** an event arriving *after* its timestamp group was finalized is quarantined in the intake journal, never shown as successfully scored or counted in the graph. Submit chronological exports in an independent practice DB before switching to present-day manual input. Do not change authentic times to force a score. This is not a high-throughput SIEM.

## Components and data boundaries

| Layer | Files | Responsibility |
|---|---|---|
| Interface | [demo/ops-console](../../demo/ops-console/) | Light-mode, responsive, build-free web application: navigation, topology, search, case forms, activity and downloads. No CDN resources. |
| Application | [scripts/tracepoint.py](../../scripts/tracepoint.py) | Uvicorn/FastAPI, loopback-only listener, restricted browser origin, UI assets and offline startup. |
| Operations store | [scripts/ops_store.py](../../scripts/ops_store.py) | SQLite events, cases, evidence links, versioned analyst reviews, source-scoped read models and case export. |
| Event processing | [scripts/ops_ingest.py](../../scripts/ops_ingest.py) | Input validation, persistent stream journal, actual frozen TGN, separate repeated-failure detector and retry-safe projection into cases. |
| Batch connector | [scripts/tracepoint_import.py](../../scripts/tracepoint_import.py) | Submit a specified local JSONL export; no background collection. |
| Bundled evidence | [seed.json](../../demo/ops-data/seed.json) · [prepare_ops_replay.py](../../scripts/prepare_ops_replay.py) | Verified published-source snapshot and deterministic regeneration from the archived artifacts. |

**Storage:** normal state lives under `runtime/tracepoint/`: `operations.sqlite` for evidence/reviews and an adjacent `.intake.sqlite3` journal for local records, scoring state and recovery. Back up the **entire directory with the app stopped**. Don't delete it to regenerate research results. Existing analyst notes for matching archival cases in `runtime/analyst/reviews.sqlite` are copied read-only into a fresh normal journal where applicable; the source file is never rewritten. Custom DB paths never import those notes. SQLite is local application storage, not a tamper-evident evidence repository. OneDrive may sync the directory according to your own settings; use pseudonyms or choose a DB path outside OneDrive for sensitive records.

**API:** read `GET /api/ops/workspace`, `/alerts/{id}`, `/alerts/{id}/export`, `/hosts/{id}`, `/ingest` and `/health` (all under `/api/ops`). Filter workspace or host detail by `?origin=LANL%20replay` or `?origin=Local%20intake`. Review via `POST /api/ops/alerts/{id}/review` with `status`, `note`, `assignee` and `expected_revision`; submit records via `POST /api/ops/ingest`. Both require JSON and the matching local `Origin` header. Do not expose this single-user service through a proxy or public tunnel. There is no external identity provider, multi-tenant access control, second-person approval or remote containment.

For log integrations, `POST /api/ops/ingest/batch` accepts `{"events":[...]}` for one timestamp group and returns one receipt per record in input order. Use the bundled JSONL connector unless you need to implement your own producer. The source selector keeps **LANL replay** and **Local intake** separate; after an accepted, visible manual event the console switches to the local source.

## Reproduce or verify

The seed was derived from archive run `tgn-s42-b1000-64ec36fb7d`, with original alert IDs, source/destination and elapsed seconds. The generator checks source fingerprints, pulls bounded observed context around the seven flags and only attaches strictly earlier contextual records as preceding evidence. Other sampled observations may fall after the event and are inventory context, not evidence available to the detector earlier. This is an alert-centered sample, **not** a source of prevalence or performance statistics.

```powershell
# Only for remaking the seed from the full set of required local archives:
.\.venv\Scripts\python.exe -m scripts.prepare_ops_replay --out .build/mentor-seed.json

# Isolated backend and evidence checks (requires project dev dependencies):
.\.venv\Scripts\python.exe -m pytest -q tests/test_ops_store.py tests/test_ops_ingest.py tests/test_tracepoint_app.py tests/test_tracepoint_import.py tests/phase2/test_streaming.py
node --test demo/ops-console/tests/model.test.mjs

# Desktop/mobile Chrome exercise; writes screenshots and a disposable .build journal:
node scripts/verify_tracepoint_browser.cjs
```

Browser QA needs Node, Chrome and the project's existing Playwright install under `dashboard/node_modules`; these are **not** runtime requirements for the app. The normal launcher validates the shipped evidence fingerprint and seeds a new database; it does not read the paper experiments at startup. To rebuild comparison tables separately, use [Rebuild-Mentor-Results.cmd](../../Rebuild-Mentor-Results.cmd) and the [results guide](../../results_mentor/README.md).

**Verified on this Windows machine (24 November 2026):** 51 backend/streaming checks and six browser-model unit tests passed. A real Chrome run at 1440 × 1024 and 390 × 844 verified topology → asset → case, a note after reload, JSON export, activity, new local intake, a same-timestamp file import, the resulting rule case and duplicate-safe retry. The initial browser session made no external requests. A separate stripped-project test launched the console and recorded/scored an observation using the installed Python dependencies, UI, seed and frozen bundle **without** a paper directory, results folder, training data or archived runs. Every verification used an isolated journal; none inserted demo notes or generated alerts into your normal workspace.

The [initial repository run](../../.build/tracepoint-suite-final.txt) had 13 failures outside the console. The [subsequent full Windows run](../../.build/final-delivery-windows-suite.txt) passed all executed tests. The suite now validates the original archive member spelling consistently and maps the hosted notebook fixture path correctly on Windows. Ten Linux-training cases and one POSIX-only supervisor test are explicitly skipped on this OS, not counted as passes; their production guards were not bypassed. Counts apply to the corresponding logged build, not to execution on an untested platform.

The [full Windows suite with the XML connector](../../.build/final-delivery-verified-suite.txt) passed 457 tests (15 platform/optional skips; one dependency deprecation warning). The [offline distribution receipt](../../delivery/prototype-verification.json) is from running the extracted ZIP with its bundled CPU-only Python. Its browser test exercised the XML preview, an actual named rule alert from three test log records, and duplicate-safe reimport without an external request.

# Live inference — implementation and deployment guide

> The [15 November experiment plan](../../phase2_online_only_plan_2026-11-15.md)
> used hosted Kaggle/Colab. The separate, verified Windows frozen-inference demo
> uses only recorded data and is documented in [Local trained prototype](local-trained-prototype.md).
> A fresh real Wazuh session still requires an authorized telemetry source.

## Status and entry points

The Phase 2 service implements frozen TGN and its three canonical ablations,
causal authentication features, a durable SQLite journal/snapshot/outbox,
authenticated HTTP input, read-only SSE/JSON output, a Wazuh archive adapter,
and `/live` in the existing dashboard. Local fixture verification is separate
from real Wazuh product integration and detection-quality evaluation.

The first service supports **authentication-only TGN bundles**. Export a selected
checkpoint with exact feature mappings before starting it. Readiness fails if
weights, flags, feature order/scaling, or runtime/bundle identity do not match.
The exporter is an engineering packaging operation; final deployment selection
still follows `research-protocol.md`.

## 1. Export on Kaggle or Colab

From the repository root in the bounded cloud runtime:

```sh
python -m cloud.phase2.export_bundle \
  /path/to/completed/run /path/to/matching/prepared/dataset \
  /path/to/new/auth-bundle --warm-up-events 1000
```

The warm-up count above is an example engineering setting, not an empirically
validated calibration period. Freeze it before held-out sessions. The exporter
verifies the completed checkpoint/manifest hashes, reconstructs the exact
categorical IDs from saved training rows, copies existing scaling statistics
and the validation threshold rule, and records the bundle hash. It does not
re-estimate thresholds on the live stream. Flow columns are rejected.

Copy `bundle.json`, `model.pt`, and `export-receipt.json` to the serving machine.
Treat the source as trusted and verify the exported hashes. The loader discards
LANL/synthetic host rosters and temporal memory and freezes network parameters.
Runtime memory is stored separately in SQLite; weights remain immutable.

## 2. Start the independent service

PowerShell, from the repository root after exporting a real bundle:

```powershell
$env:LATMOVE_BUNDLE = 'C:\path\to\auth-bundle'
$env:LATMOVE_JOURNAL = 'C:\path\to\runtime\lab.sqlite'
$env:LATMOVE_ENVIRONMENT = 'lab-development-01'
$env:LATMOVE_WRITE_TOKEN = '<separate secret for the collector>'
$env:LATMOVE_READ_TOKEN = '<separate read-only secret>'
$env:LATMOVE_MODE = 'live'
.venv\Scripts\python.exe -m uvicorn latmove_tgn.api.live_app:create_app --factory --host 127.0.0.1 --port 8014 --workers 1
```

Tokens must be distinct. Start the dashboard using its existing `npm run dev`
command, open `/live`, and enter the API URL and read-only token. The browser
holds that token in component memory, sends it in Authorization headers, and
never posts events or resets state. Opening more tabs only reads the outbox.

For a remote manager, terminate HTTPS at a configured reverse proxy, restrict
network access to the ingestion endpoint, and forward Authorization unchanged.
Disable SSE proxy buffering. Set `LATMOVE_CORS_ORIGINS` to comma-separated exact
dashboard origins. Keep one worker and one journal per environment; a second
owner is rejected by a process-lifetime SQLite lock. Mode/environment/bundle or
lateness changes require a new journal, not relabelling an existing state epoch.

## 3. Wazuh manager configuration

Normal authentication history is required, not just upstream alerts. Enable the
Wazuh all-event JSON archive deliberately in `/var/ossec/etc/ossec.conf`:

```xml
<global>
  <logall_json>yes</logall_json>
</global>
```

Merge into the existing global configuration and restart the manager according
to that installation's runbook. Set scoped collection and disk retention.
Default archive: `/var/ossec/logs/archives/archives.json`. Deploy this package
and its runtime dependencies on the manager (or a colocated reader with access
to the same archive and durable cursor volume).

```sh
export LATMOVE_WRITE_TOKEN='<collector secret>'
python -m latmove_tgn.connectors.forwarder \
  --archive /var/ossec/logs/archives/archives.json \
  --cursor /var/lib/latmove/wazuh-cursor.sqlite \
  --url https://your-scorer.example \
  --environment lab-development-01 --producer wazuh-manager-01
```

Mappings:

- Linux `sshd` accepted/failed authentication records: `data.srcip` →
  `agent.name`; account from `dstuser`/`srcuser`. Manager timestamp is explicitly
  identified as such; it is not claimed as a high-precision source clock.
- Windows Security 4624/4625: `data.win.eventdata.ipAddress` →
  `data.win.system.computer`, account/package/logon type from event data.
  Event `systemTime` is preferred to the manager timestamp.
- Native ID: manager name + Wazuh `id`. Without it, a persisted file-generation
  UUID + byte offset preserves distinct repeated logins. Producer ID is stable.
- Unresolved endpoints (including `-`), naive timestamps, and non-zero
  sub-microsecond precision are rejected explicitly and saved for review.
  Windows timestamps with a seventh zero digit are lossless at microseconds.
- Unsupported non-authentication records advance the cursor without ingestion.
  Full log text in API output is capped at 8192 characters; the original reference
  identifies the source record. UI renders it as text, not HTML.

The forwarder acknowledges offsets **after** server acceptance. A crash after
HTTP acceptance but before cursor commit causes safe redelivery. Network errors,
401/403 and 5xx retain the offset and retry with capped exponential backoff;
409/422 are persisted in its `rejected` table. The server independently deduplicates.

Rename rotation is supported while uncompressed old files remain in the archive
directory. The tailer drains the old generation before opening the new one and
finds an old inode after restart. Retain these files until the cursor advances.
Copy-truncate, missing unread generations, and overwritten cursor anchors fail
explicitly rather than skipping history. Wazuh deployments that compress/move
files into date subdirectories need a retained uncompressed staging archive or
a follow-up rotation adapter; that configuration is not yet integration-tested.

## 4. Canonical HTTP contract

`POST /live/events`, writer bearer token; one JSON record per request:

```json
{
  "schema_version": "auth-event-v1",
  "environment_id": "lab-development-01",
  "producer_id": "collector-01",
  "external_event_id": "native-record-123",
  "event_time_us": 1794384000000000,
  "timestamp_resolution_us": 1000000,
  "clock_provenance": "endpoint-UTC",
  "source_host": "10.0.0.11",
  "destination_host": "lab-target-02",
  "user": "labuser",
  "authentication_type": "SSH",
  "logon_type": "RemoteInteractive",
  "outcome": "success",
  "connector_version": "collector-v1",
  "original_event_ref": "journal:123"
}
```

Use the actual event timestamp; the example is a historical record. Unknown
optional account/category fields are null. Outcome `unknown` is journalled
unscored. Missing host identities are rejected. Labels, scenario IDs, supplied
scores, and unknown extra fields fail validation. Server receive time is generated
at ingestion. Future skew above 60 seconds is rejected.

Responses: 202 accepted/duplicate/quarantined/unscored (inspect JSON status),
401 authentication, 403 environment, 409 reused ID with changed content,
422 invalid schema/clock, 503 queue/journal capacity or halted scorer.
Identity is environment + producer + external event ID; each journal is bound
to one environment. Identical content redelivery has no second state transition.

Read endpoints, reader bearer token:

- `GET /live/health`: bundle/mode/epoch, backlog, warm-up, capacity and worker failure.
- `GET /live/decisions?after=0&limit=200&alerts_only=true`: portable JSON alert export.
- `GET /live/stream`: SSE `decision` events, persistent processing IDs, heartbeats,
  and `Last-Event-ID` resume. A cursor beyond this journal returns 409. Consumers
  must check state epoch on reconnection; event IDs belong to that epoch.

## 5. Causality, durability and resource policy

Default event-time allowance is two seconds. A timestamp group closes at
`max_pending_event_time - allowance`, or when the pending stream has been idle
for the allowance. All members are scored from one pre-group state, sorted by
stable producer/external ID; observe occurs once for the entire group. Later
arrivals at or before the finalized timestamp are quarantined, never rescored.
Integer microseconds preserve arrival timestamps; model deltas remain seconds.

Accepted events are journalled before responding. Each scored group atomically
persists its weights-free feature/model snapshot, finalized time, decisions, and
outbox sequence in one SQLite transaction (`WAL`, `synchronous=FULL`). Recovery
loads the last committed snapshot and processes still-pending journal groups.
Publication reads only committed outbox rows. This is one logical state update
per unique scored event on a single owner, not distributed exactly-once delivery.

Initial bounds: 100000 journal records, 10000 pending records, 10000 host identities.
At event/queue capacity, reject before acceptance. At host capacity, mark the
whole timestamp group unscored rather than evicting memory inconsistently.
Lifetime counts/history stay bounded by the journal cap; no automatic pruning
of deduplication keys or cumulative features is performed. Archive and start a
new explicitly identified environment session when capacity is reached. Do not
delete a running journal to bypass these limits. Outbox history lasts the session.

Scoring latency includes causal features and the neural score call per group.
Receive-to-decision excludes final snapshot serialization/commit; it is not the
receive-to-dashboard acceptance metric. The displayed recent p95 is a small
rolling diagnostic, not the 30-minute load-test result.

## 6. Verification and remaining acceptance work

```powershell
.venv\Scripts\python.exe -m pytest tests/phase2 -q
```

Tests use fixed, untrained numerical fixtures for bundle parity, causal ordering,
duplicates, crash boundaries, owner exclusion, unknown fields, Wazuh mappings,
tailer retry/rotation and API/SSE contracts. A separate receipt verifies a real
downloaded trained checkpoint on artificial fixed feature vectors.

The browser test exercises an actual local file → forwarder → HTTP → inference →
outbox → SSE → two-tab browser path using a Wazuh-format fixture and explicitly
untrained weights. From `dashboard`, after `npm run build`:

```sh
npx playwright test --config playwright.live.config.ts
```

The test starts temporary local services on 3104 and 18114 and checks duplicate
delivery, reconnects and escaped raw log text. It is fixture integration evidence,
not an executed Wazuh manager/endpoint deployment.

Still required: exact bundle export on cloud, real three-host logs through a
standard Wazuh installation, actual browser end-to-end evidence, 10 events/s for
30 minutes, p50/p95/p99 latency including dashboard delivery, RSS/restart timing,
and independent held-out detection evaluation. See `progress.md` for current
results and dependencies. Elastic/Splunk are portable JSON integration possibilities,
not tested product integrations.

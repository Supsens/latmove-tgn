# Three-host live lab — collection checklist

Status: runbook prepared; real collection not yet executed. Docker Desktop's
Linux daemon was unavailable at the Day 1 inspection.

1. Provision three isolated, authorized VMs/containers with distinct hostnames
   and reachable SSH endpoints; record CPU, memory, OS, clock synchronization,
   Wazuh versions and endpoint agent IDs. Avoid production credentials.
2. Enroll endpoints into a standard Wazuh test manager. Enable scoped all-event
   JSON archives and retain uncompressed rotated files for the forwarder.
3. Follow `docs/phase2/live-integration.md` to export the auth-only bundle, start
   the independent scorer, forward the archive, and connect `/live` read-only.
4. Record development sessions: ordinary login, failed password, benign
   administrator fan-out, and controlled A → B → C account use. A chain is not
   automatically an attack. Keep manual annotations in a separate session file.
5. Demonstrate one **new** authentication: source record → durable forwarder ID →
   API receipt → new decision/outbox ID → browser. Save measured timestamps and
   the bundle hash. Opening/closing another browser must not affect event counts.
6. Deliver the same record twice, reconnect SSE, and restart the scorer. Verify
   no second state update. Inject equal timestamps and late records to exercise
   the documented group/quarantine policy. Record rejected/unscored events.
7. Freeze the serving model and settings before collecting at least five held-out
   sessions across multiple days. Do not adapt features, thresholds or weights on
   held-out activity. Preserve a separate frozen-transfer versus lab-trained result.

Store original logs and annotations separately. A session manifest should include
session ID, environment ID, UTC start/end, development/held-out split, bundle hash,
configuration hash, hardware, original-log hashes, and annotation-author provenance.
None of session labels, scenario names, or attack tags belongs in inference JSON.

Replay uses a **new** journal with `LATMOVE_MODE=replay`; retain original event
times and precision. Do not label file replay or fixed numerical fixtures as new
endpoint collection or measured detection quality.

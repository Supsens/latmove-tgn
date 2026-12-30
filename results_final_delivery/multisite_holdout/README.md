# Independent authentication teaching fixture

`guzu_soc_auth_holdout.parquet` is a frozen copy of the login attempts from a new-to-this-project publisher, the [Splunk SOC Authentication Monitoring Lab by Khaya Guzu](https://github.com/Khayaguzu/splunk-soc-authentication-lab/tree/0ede07770fa549faaa54817d895ab215923005df). It is a small, synthetic, single-incident fixture. It is **not** a capture of a real intrusion, a lateral-movement benchmark, an independent enterprise/site replication, or a basis for claiming generalization. No models or scores were used to select, label, or extract these rows.

## What the labels mean

The publisher's [README](https://github.com/Khayaguzu/splunk-soc-authentication-lab/blob/0ede07770fa549faaa54817d895ab215923005df/README.md) describes normal activity plus one controlled, fictional external-source brute-force incident; the [incident report](https://github.com/Khayaguzu/splunk-soc-authentication-lab/blob/0ede07770fa549faaa54817d895ab215923005df/docs/INCIDENT_REPORT.md) specifies the simulated origin, VPN destination, and time bounds (failed logins 09:02:11–09:04:35 and a successful login at 09:04:49 on August 7, 2026). `label=1` is membership in that published synthetic incident, matched on its independently documented origin and checked against the documented destination and timestamps. `label=0` is the remainder of the pinned fixture's login attempts, i.e. its documented normal background. This is not an intrinsic property of the Windows event code. Both classes include successful and failed logins. The adapter rejects a campaign-origin row outside the documented incident; it never silently relabels it as background. This attribution method is only appropriate for this exact publisher snapshot, not for unseen events or other corpora.

Of 40 source events, 9 logoffs (4634) are out of scope. All 31 login attempts are retained with no resampling: 13 campaign (12 failed, 1 successful), 18 background (7 failed, 11 successful). The login rows form 9 observed origins and 8 destinations; the entire positive class targets **one** destination. The label is therefore clustered within one known origin and one short burst; these are not 13 independent attacks. Endpoint identity, timing and action mix can make this small fixture easy to memorize or separate. Any benchmark should keep it outside all model fitting and threshold selection, use the same exact artifact for all arms, and report its scope separately from genuine internal multi-hop movement.

## Normalized schema and integrity

- `timestamp`: Arrow `timestamp[us]`, zone-naive because the publisher supplies wall times without time zone. Stable chronological order, ties retained in source CSV order. All timestamps are on 2026-08-07; retained window 08:00:12–13:17:24. Do not assume UTC or interleave with other datasets. If needed, use elapsed seconds relative to the first row.
- `source_host`: the source IP identifier; `destination_host`: the target host identifier. Identifiers are retained exactly except IP canonicalization; the publisher describes the data as fictional/documentation-only. Usernames are not copied.
- `authentication_type` and `logon_type`: `Unknown`; neither a protocol/package nor a Windows logon subtype is recorded. A VPN host name does not establish either field. No source session identifier is present; no synthetic session identifiers are added.
- `success`: `True` for 4624, `False` for 4625, checked against the CSV outcome. It is separate from `label` (`int8`, 0 or 1).
- Source commit: `0ede07770fa549faaa54817d895ab215923005df`; CSV SHA-256: `417c21578487e50cfb75b6d69d63f635ebb4ea96253fa83ed49683850c366b26`. License: [MIT](LICENSE-GUZU.txt).
- Parquet SHA-256 (PyArrow 25.0.1): `68f3ff5fb31d558b2929a3c996b84bd6d33346b5baacef33da404d6a8ebc3759`. Another PyArrow version may serialize identical logical rows differently.

From the project root, run in PowerShell with the project virtual environment. The download is a static CSV only; no publisher software or attack procedure is executed.

```powershell
$guzuSource = Join-Path ([System.IO.Path]::GetTempPath()) ('guzu-' + [guid]::NewGuid() + '.csv')
curl.exe --fail --location --output $guzuSource 'https://raw.githubusercontent.com/Khayaguzu/splunk-soc-authentication-lab/0ede07770fa549faaa54817d895ab215923005df/data/splunk_authentication_logs.csv'
if ($LASTEXITCODE -ne 0) { throw 'Static source download failed' }
.\.venv\Scripts\python.exe results_final_delivery/multisite_holdout/normalize_guzu.py $guzuSource results_final_delivery/multisite_holdout/guzu_soc_auth_holdout.parquet
.\.venv\Scripts\python.exe -m pytest -q results_final_delivery/multisite_holdout/test_normalize_guzu.py
```

## Higher-fidelity public candidates screened

- [University of Guelph Windows-APT 2025 v3](https://data.mendeley.com/datasets/b8fmtzvpy8/3): genuine telemetry from prerecorded lab emulation, but no independent per-row campaign/background ground-truth field in the exported CSV header. The pre-locked gate was Windows Security IDs 4624/4625, logon types 3/10, both endpoints and actual outcomes, plus independently attributed lateral-movement positives and benign negatives. Wazuh ATT&CK tags are not those labels: the [authors explain in §4.5](https://pmc.ncbi.nlm.nih.gov/articles/PMC12950481/#sec0011) that benign system events can receive those tags. [V4](https://data.mendeley.com/datasets/b8fmtzvpy8/4) keeps telemetry unchanged and adds inferred scenario membership based on ATT&CK matches and episodes; these are not independently adjudicated attack/benign labels. Rejected structurally after reading the combined CSV header, not a completed log-row census.
- [KREONET IAM Anomaly Detection Dataset 2026](https://github.com/KREONET/auth-anomaly-dataset): synthetic, has direct labels and client IP, but its published schema lacks a destination host; a software subsystem, federated entity or client ID is not a destination machine. Not treated as a directed host-authentication stream.
- [University of Twente SSH research dataset](https://www.simpleweb.org/wiki/index.php/SSH_datasets): the published methodology creates heuristic **flow** labels using host authentication results; no independently row-aligned attack/benign and outcome fields were established for the host log rows. Not treated as lateral movement.
- [Splunk BOTS v3](https://github.com/splunk/botsv3): publicly released scenario logs and exercise evidence, but no published per-authentication ground-truth file found. No classification from exercise queries or alert conditions.
- [DARPA OpTC / Five Directions](https://github.com/FiveDirections/OpTC-data): the [published Euler evaluation](https://par.nsf.gov/servlets/purl/10440905) uses annotated flow-start events for OpTC, not directed authentication attempts with known logon outcome. Not repurposed as login labels.
- [CAM-LDS](https://zenodo.org/records/18390561): captured Linux authentication logs plus scenario timing. Publisher excludes normal user simulation and describes unclassified idle system activity alongside attack consequences. Neither an explicit login-level negative class nor independently matched login positives was established.

No eligible new independently labeled multi-hop enterprise authentication capture was established by this screen.

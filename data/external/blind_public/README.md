# LMDG: qualification audit, not a model result

Mabrouk, Hatem, Mamun and Saad released [LMDG through NRC Canada](https://doi.org/10.4224/40003589) under the Open Government Licence – Canada. The release page describes 35 executed multi-stage attacks. The [paper](https://arxiv.org/html/2508.02942v1) explains the orchestration and process-tree labels; the [authors' project](https://github.com/AnasSalah9/LMDG-Lateral-Movement-Dataset/tree/be76d105858cb3b74d9de5b89d4cfaaefe9b392e) supplies execution metadata. No emulation was run in this audit.

**Decision:** not scored as a second host-authentication-path benchmark in this round. The label package identifies the *host on which a labeled event was recorded*, not the source and destination of a completed remote logon. Its 74 CSVs have 2,121 rows from seven hosts across 29 distinct scenario/version/trial triples. There are no event 4624 (successful logon) or 4625 (failed logon) label rows. Four event 4648 rows describe use of explicit credentials, not proof of successful remote access. These counts cover only the public label package, not the raw host logs or the actual number of attacks.

The authors' [scenario 1, version 1, trial 1 execution reports](https://github.com/AnasSalah9/LMDG-Lateral-Movement-Dataset/tree/be76d105858cb3b74d9de5b89d4cfaaefe9b392e/Labeling_Engine/Caldera_Attacks_Reports/LMT_SC-1_V-1_TRIAL-1) contain successful remote activity on Oct 25 and later network-share access on Oct 27. An operation's exit status and executing agent host are not two destination-side logon event IDs. In particular, section II-D3 of the paper explains that the orchestrated execution used an agent on a domain controller in place of the SSH transition in its illustrative scenario. Stitching consecutive agent hosts, or declaring all logons during those steps malicious, would introduce an unverified path label. A confirmed remote-file access also does not by itself establish a new foothold on that file server.

The host archive advertises 3,246,200,798 bytes; the 7z directory was read using HTTP byte ranges without unpacking it. It contains 22 Windows security EVTX files in 17 compressed groups. A subsequent, separately preregistered test could take complete endpoint inventories, independently reconstruct which successful remote actions crossed host boundaries, establish a documented identity/time convention, and resolve them to destination logon records plus all background candidates. Do not use the predictor or its output to perform that adjudication. Distinguish unresolved from confirmed negative cases and consider multi-day campaigns as a distinct protocol.

## Reproduce the label inventory

`labels.7z` is the unmodified 12,114-byte **Labelled Malicious Events** download linked by NRC. SHA-256: `73a8b2bc9a70738085ce95a70636333c7e993b379b95f0749c45472682fef64f`. From the repository root, on Windows:

```powershell
tar -xf data/external/blind_public/labels.7z -C data/external/blind_public
.venv/Scripts/python scripts/blind_public_adapter.py --write-receipt data/external/blind_public/label_inventory.json
.venv/Scripts/python -m pytest -q data/external/blind_public/test_lmdg_eligibility.py
```

This script performs an eligibility audit only; it does not read predictions, fit a model, or output a leaderboard.

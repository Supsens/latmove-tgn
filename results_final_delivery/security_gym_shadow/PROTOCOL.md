# Security-Gym v4.1 seven-day SSH authentication transfer

Endpoint fixed before scoring: whole public seven-day stream, original publisher
labels, all explicit accepted/failed OpenSSH authentication decisions with valid
source IP, UTC timestamp, and binary label. Do not sample or tune a threshold.
The previous LANL trial supplies all five networks/estimators and decision rules.
Start this site cold and observe all eligible events in time order. Retain tied
seconds as a single update group. Preserve duplicate captured observations.

Query only the `auth_log` source from the read-only SQLite event table. Detect a
literal OpenSSH decision prefix ("sshd[…]: Accepted/Failed <method> for …", or
equivalent unbracketed sshd form); allow password, publickey, keyboard-interactive
(with or without /pam), none, hostbased, and gssapi-with-mic methods. Ignore PAM
session notices, disconnects and unknown messages. Compute outcome inside SQLite;
do not return usernames, raw lines, commands, or unrelated telemetry. Do not
use labels, attack type, campaign identifier, or source IP values as predictive
features. Pseudonymize IPs into structural node references. One normalized
destination as documented by the publisher; map its documented normalized IP to
the same node if it is ever the source. Authentication family SSH (LANL OOV),
logon class Network (remote network service). Model inputs are the six existing
observable fields, no refitting, scaling updates, category adaptation or cutoff
selection. Labels and campaign IDs are retained separately only for evaluation.

Report total eligible, exclusion counts, dates/ties, rank by threshold-free AP,
distinct scores and largest tie, matches, unmatched and missed labels, and
campaigns matched. Zero positive references means AP is undefined; no inference
about live incidents. The seven-day data are a *composition* of real server
background and lab-generated scripted SSH campaigns against one normalized
target, with publisher time-window/source labels. This is an adjacent task,
not multi-host movement, and repeated timestamps/campaigns are not independent.
Do not ship the source database, addresses, row-level scores or raw logs.

Source: [publisher](https://huggingface.co/datasets/j-klawson/security-gym-v4)
at revision `882fc62b5038596d016acbeb4ca4feb6d17d6cd1`, version DOI
[10.5281/zenodo.21763493](https://doi.org/10.5281/zenodo.21763493), member
`exp_7d_brute_v4.db.zst`; official size 163895433 bytes, MD5
`338a73eced346420ceea1eab9b3cce94`. Enforce at most 2.1 GB decompressed.

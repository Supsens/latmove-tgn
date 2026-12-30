# Windows audit-record correlation in two published captures

One successful sign-in in the RDP recording shares a nonzero identifier with an explicit-credential attempt and two Kerberos ticket requests. Three joined record pairs describe one sign-in context. The LDAP recording contains populated identifiers on all three successful sign-ins, but none match its recorded ticket request. These results measure the coverage of identifier-based corroboration in two selected recordings. They provide no denominator of independently verified two-hop incident paths.

| Publisher recording | All records | 4624 / 4648 / 4769 | 4624 with nonzero GUID | Distinct 4624 with corroboration | Type-3 / usable client IP / named cross-host | Eligible two-hop pairs |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| RDP interactive, SDWIN-191027055035 | 5,489 | 18 / 2 / 3 | 12 | 1 | 12 / 9 / 4 | 0 |
| LDAP group query, SDWIN-200806130039 | 619 | 3 / 0 / 1 | 3 | 0 | 3 / 2 / 2 | 0 |

## Evidence and scope

OTRF documents each recording at scenario level. The scenario annotation supplies context for the overall capture. It does not attribute each sign-in to the operator or identify which two successful logons form a causal chain. Each archive contains a single JSON event stream. We selected two public lab recordings with different operator workflows from the same publisher. This convenience sample measures neither enterprise prevalence nor sensitivity. [RDP metadata](https://github.com/OTRF/Security-Datasets/blob/d9d40ef123d2c87d5d3df28c96bcab4f0faccc87/datasets/atomic/_metadata/SDWIN-191027055035.yaml) · [LDAP metadata](https://github.com/OTRF/Security-Datasets/blob/d9d40ef123d2c87d5d3df28c96bcab4f0faccc87/datasets/atomic/_metadata/SDWIN-200806130039.yaml)

Within each archive, the audit checks for repeated Security records by reporting computer, channel and record number. For each 4624 it joins the nonzero LogonGuid to 4769 LogonGuid across computers, and separately to the subject LogonGuid and target TargetLogonGuid of same-computer 4648 records. A 4769 reports a ticket request. A 4648 reports an explicit-credential attempt. Only the 4624 reports a successful logon. The RDP recording yielded zero subject-field matches, one target-field match and two ticket matches. The three joins all identify the same 4624. [Microsoft 4624](https://learn.microsoft.com/en-us/windows/security/threat-protection/auditing/event-4624) · [Microsoft 4648](https://learn.microsoft.com/en-us/windows/security/threat-protection/auditing/event-4648) · [Microsoft 4769](https://learn.microsoft.com/en-us/windows/security/threat-protection/auditing/event-4769)

The separate observability check starts with type-3 network logons. It excludes loopback, unspecified and unavailable client addresses. The entire capture supplies a retrospective address map from Sysmon event 3, using source/destination IP and hostname pairs where available and the reporting computer at the local endpoint (source for initiated connections, destination for received connections). The map retains only a single unambiguous hostname per address. A remaining cross-host sign-in has a named client and a different reporting computer. Eligible two-hop pairs require two such sign-ins through one common host, three distinct hosts and a strictly positive gap of at most 300 seconds on the exported EventTime clock. Whole-second ties, unresolvable addresses, incomplete capture coverage or host clock differences can hide a connection. The zero counts are conditional on these rules. No ranker was evaluated against this audit. [Microsoft Sysmon event 3](https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon#event-id-3-network-connection)

## Reproduce

Run from the repository root with Python 3.11 or later.

~~~sh
python research/journal_windows_transfer/audit.py --out .build/windows-transfer-repeat
~~~

The script downloads the two commit-pinned archives into memory, verifies their SHA-256 digests, parses their recorded JSON and emits two aggregate CSVs and one provenance JSON. To reproduce offline, pass a directory containing the original archives named SDWIN-191027055035.zip and SDWIN-200806130039.zip through the optional --cache argument. The outputs contain aggregate counts and public archive metadata. The per-source URLs and SHA-256 digests are in sources.json.

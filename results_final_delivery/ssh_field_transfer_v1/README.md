# SSH field transfer: workload, not classifier accuracy

The five LANL-frozen arms raised **zero flags on each scored stream**. This establishes
their workload on the stated external observations at their original cutoffs, not the
absence of attacks or generalization of their LANL ranking.

| Source | Auth lines checked | Eligible remote SSH decisions | Scored | Independent positive class? |
|---|---:|---:|---:|---|
| Organization X (field) | 4,334 | 1 | 1 | No; no matching auth rule on the eligible event. |
| Organization Y (field) | 3,111,108 | 777,624 | 100,000 | No; the published auth targets incorporate the same explicit outcome that is available to the models. |
| AIT-LDS v2.1 fox (testbed) | 572 in its one annotated auth file | 1 | 1 | No positive on the eligible event. Twelve other/noneligible log lines had publisher labels. |

X and Y are distinct public-sector sources in the [publisher's web-server log
release](https://zenodo.org/records/20001206). The intake required an explicit SSH
server authentication outcome, source address, logging hostname and timestamp. Five
auth rotations and the publisher's YAML per site were read by verified byte ranges;
web requests, syslog and packet captures were not downloaded. No raw events were kept.
The fixed mapping was SSH / Network with success taken from the event. A source address
and a destination logger hostname are distinct identifiers unless their literal values
coincide; no hostname-to-IP reconciliation was available. The graph can therefore miss
real cross-role host links. Timezone-free log times are interpreted on one within-site
clock, not for comparisons across sites.

X had one successful eligible login. Y had 777,571 failed and 53 successful eligible
logins after dropping 75 identical records, with 564 outcome-text lines that did not
satisfy the full parser. A literal, case-insensitive audit of publisher SSH-specific
filters matched 777,571 eligible Y records; this is a rule-hit count, not an adjudicated
incident count. Y's prespecified score prefix contains 90,939 complete timestamp groups,
956 source aliases and one destination logger. Do not extrapolate the zero flags to the
remaining 677,624 unscored Y events. No rate pooling or accuracy ordering.

The [AIT publisher](https://zenodo.org/records/19483937) describes simulated users on
an instrumented cyber-range, names individual attack-related log lines, and permits
unmatched lines in annotated files to be treated as normal under its labeling policy.
The alphabetically first non-PCAP testbed, fox, was registered before inspecting its
records: 24 auth rotations, one with a matching annotation file. Each annotation joined
by the one-based line number in the unfiltered log. The single eligible in-window SSH
record was not a positive; the other 23 files were not silently counted as labeled.

Two [University of West Florida](https://datasets.uwf.edu/data/) Parquet footers were
also screened, not scored. The ZeekData22 2022-02-06 weekly file contains connection
fields and tactic labels rather than authentication outcomes. The HostData25 2025-07-20
weekly file contains connection and generic syslog fields without a separate auth
outcome column. No general syslog, traffic or user-command records were read. These
two checks do not purport to exclude every UWF release.

Receipts: `site-x.json`, `site-y.json`, `ait-fox.json`, and `uwf_schema.json`. See
the sibling `ssh_field_transfer/PROTOCOL.md` and the three Python modules there.
From the workspace, run `python -m results_final_delivery.ssh_field_transfer.site --out
FRESH_DIRECTORY`, then `python -m results_final_delivery.ssh_field_transfer.fox
FRESH_DIRECTORY/ait-fox.json` and `python -m results_final_delivery.ssh_field_transfer.uwf_schema
FRESH_DIRECTORY/uwf_schema.json`. These commands need public HTTPS access and verified
frozen control assets already installed; they never invoke software furnished by the datasets.

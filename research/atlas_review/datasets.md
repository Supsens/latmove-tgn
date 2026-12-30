# Which records can establish a multi-host path?

Research review, 12 December 2026. Scope is passive analysis of published datasets and the existing Tracepoint evidence. The accepted project calls for LANL authentication and flow features, risk and explanation, time-ordered path retrieval, and held-out families. Those questions require different labels.

## Recommendation

Keep LANL for chronological event detection. Keep the project simulator for exact event-ID path recall and explicitly identify the family split as simulated. Add a compact, independently recorded **route observability** case using PicoDomain. It is a controlled Windows laboratory, one documented segment of one campaign, previously examined by this project. It measures what two sensors could have shown an investigator. It supplies no independent count of exact malicious logon sequences. The three other external datasets in Atlas serve as stress tests of event-score transfer.

The decisive distinction is between a campaign ID, a timed host route and a list of specific logons linked by the investigator or instrumented test. A campaign can branch, overlap unrelated activity or change targets without passing through the previous target. A timed route can have many compatible event sequences. A linked sequence identifies the individual records and their predecessor relationship. Only the last can answer whether a model selected the exact sequence. An empty reference set yields undefined recall. A valid documented route with an invisible hop is a missed route under a sensor-limited protocol.

## New check on the pinned PicoDomain capture

[Laprade, Bowman and Huang, §VI.A](https://arxiv.org/pdf/2008.09192) report that the handwritten timings are accurate to within one minute. [Publisher repository at the project revision](https://github.com/iHeartGraph/PicoDomain/tree/4581111701c78bdad42275b1b37e4e0a45ef368f) contains the operator workbook and the Zeek logs. The repository lists GPL-3.0. Distribute the aggregate table, provenance and code, with a link to the original source artifacts. Keep scenario details and workbook data out of model features.

I verified both local SHA-256 digests against [the adapter](../../scripts/blind_pico_adapter.py) and reprocessed all three days in memory. The workbook's Red Activity rows 19–20, 36–37 and 39–40 describe the three consecutive transitions on 20 July 2019. The project maps each directed pair using the workbook's workstation sheet. Use each recorded action through its first callback, endpoints inclusive, with the same padding on both sides. The primary padding of 60 s was already used by the project. The other widths below are exploratory sensitivity checks.

The internal, non-self streams contain 1,678 explicit NTLM successes on six hosts and 3,517 normally completed TCP connections on seven hosts. The adapter admits Kerberos application exchanges with known outcome as well, but none qualified. NTLM time is the recorded negotiation second, rounded down. The success indicator becomes known later. TCP time is the ceiling of start plus duration, using Zeek SF records with valid durations. These are completed records replayed retrospectively. Interpret TCP as transport evidence only.

| Seconds added on each side | NTLM matches by hop | TCP matches by hop | All TCP rows in each window | Compatible TCP row triples |
|---:|---|---|---|---:|
| 0 | 2, 0, 0 | 0, 2, 0 | 0, 4, 1 | 0 |
| 15 | 2, 0, 0 | 2, 2, 1 | 2, 4, 4 | 4 |
| 30 | 2, 0, 0 | 2, 2, 1 | 2, 7, 4 | 4 |
| **60** | **2, 0, 0** | **2, 2, 1** | **4, 10, 5** | **4** |
| 120 | 2, 0, 0 | 2, 3, 1 | 7, 12, 6 | 6 |

At 60 s the first NTLM matches are both +19 s from the operator action. The TCP matches occur +33 and +33 s, +15 and +15 s, then +28 s from the respective actions. Callback gaps are 23, 22 and 16 s. Thus removing padding changes the TCP result. Pairs sharing the same rounded second have distinct Zeek UIDs and distinct raw timestamps. None can be singled out by the workbook. With disjoint, ordered windows the product of the three per-hop counts gives the number of matching row triples. I also enumerated all triples drawn from the three windows without endpoint filtering, requiring continuous direction and four distinct hosts. The counts in this capture equal those in the last column. All four compatible triples at 60 s represent **one** directed host route.

The [earlier audit](../journal_external/pico_overlap.json) has two NTLM observations across all pairs in each primary window. Two of the three windows have no matching directed observation, so even an oracle selecting among admitted NTLM records cannot return this route. The two compatible first-hop records involved a recurring pair, which weakens their attribution. All three windows shifted back one day were within the respective stream spans and had zero endpoint matches. Only the first forward-shifted window was in span. These checks cannot estimate a false-positive rate or certify continuous capture. The [earlier study](../../paper/phase3/source/article-pico.tex) also tested different, older frozen scorers. Its results must remain separate from any new Atlas model replay.

### Reproducing the sensitivity table

Run the following from the project root with the existing local archives, Python and libarchive bsdtar. The function `references()` returns windows already padded by 60 seconds. The correction below removes this before applying each test width.

```python
import itertools, math, sys
sys.path.insert(0, "scripts")
import blind_pico_adapter as pico

streams = [[e for e in pico.telemetry(transport=mode) if e["success"]]
           for mode in (False, True)]
hops = pico.references()[0]["hops"]
for width in (0, 15, 30, 60, 120):
    for stream in streams:
        windows = [[e for e in stream
                    if h["start"] + 60 - width <= e["timestamp"] <= h["end"] - 60 + width]
                   for h in hops]
        counts = [sum(e["source_host"] == h["source_host"] and
                      e["destination_host"] == h["destination_host"] for e in rows)
                  for h, rows in zip(hops, windows)]
        continuous = sum(1 for a, b, c in itertools.product(*windows)
                         if a["destination_host"] == b["source_host"]
                         and b["destination_host"] == c["source_host"]
                         and len({a["source_host"], b["source_host"],
                                  c["source_host"], c["destination_host"]}) == 4)
        print(width, len(stream), counts, list(map(len, windows)), math.prod(counts), continuous)
```

This is a sensor audit. Feeding the three operator windows into candidate generation would leak the answer. For a model test, score the entire stream before opening the operator reference. Freeze the review allowance, clock conventions, maximum gap, path lengths, continuation cap, ranking and tie rules. Count a timed-route match only for one returned path with all three edges in order and within their intervals. Show the number reviewed, the number compatible with each hop and the number of complete compatible routes. An unmatched proposal remains unadjudicated. A TCP scoring experiment changes input modality and cannot be presented as the effect of adding flow context to a login model.

## Evidence by source

| Source and access | Verified scope and limits | Best use |
|---|---|---|
| [LANL Comprehensive, Multi-Source Cyber-Security Events](https://csr.lanl.gov/data/cyber1/), DOI 10.17021/1179829. Publisher requests usage information and states a copyright waiver. | 58 days of de-identified, one-second events. Red-team rows identify time, account and directed pair. The public schema has no incident, predecessor, family or session ID connecting logons. Flows come from selected routers. Failure logging is conditional on a user having at least one success. | Tagged event detection, history and flow availability. The project's 749 annotation rows yield 715 distinct keys, 700 unique matches, 14 absent and one ambiguous key. The enriched test retains 50 tagged events, all from two previously tagged source hosts. None had a prior same-pair completed flow in 30 minutes. Never describe unmatched events as confirmed benign. See [study design](../../paper/atlas/source/framework.tex). |
| [Synthetic enterprise authentication logs](https://github.com/codewithdaniel1/lateral-movement-detection/blob/main/docs/DATASET.md), public generator description and data link. | The producer labels groups and techniques. The [project audit](../atlas_public/group_coverage.csv) finds zero fully continuous groups among 10,249 test groups with multiple directed records after self-loop removal. All four positive transferred alerts were self-logons. | Group coverage, event transfer and a check for label misuse. Finding a convenient subsequence would define a different target. Keep publisher labels and endpoint role tokens out of features. |
| [Unraveled](https://doi.org/10.1016/j.comnet.2023.109688), [pinned public release](https://gitlab.com/asu22/unraveled/-/tree/d2ea90055d82fa448ab20588a13e3ec8bfd74816). | Ten of fourteen exports on nine recording hosts. The [existing coverage report](../../delivery/results/new_datasets/coverage.csv) has 27 stage-positive rows, four confirmed self-logons and 23 unresolved unequal tokens. Among 1,079 records with explicit source address and unequal endpoints there are zero positives. Separate host clocks cannot establish an ordered relay. | A stage-recognition stress test. Disclose the four unprocessed exports and the lack of confirmed inter-host positives. The overall AP does not measure confirmed movement. |
| [Risk-Based Authentication](https://github.com/das-group/rba-dataset), publisher's public distribution. | A single service and pseudonymous IP tokens. Three account-takeover labels in the retained 200,001-row prefix. | A change of event task. One logical destination cannot support multi-host reconstruction. |
| [NRC LMDG](https://doi.org/10.4224/40003589), [study](https://arxiv.org/abs/2508.02942). Local label inventory only. | The [prior inventory](../../data/external/blind_public/label_inventory.json) found 2,121 labels across 29 trial triples, zero Windows 4624/4625 decisions and four 4648 explicit-credential attempts. Attempts cannot certify successful target logons. The full host archive was outside this screen. | A future cross-log adjudication study if independent links can be established. Avoid assuming all steps were successful. |
| [DARPA OpTC](https://github.com/FiveDirections/OpTC-data), public operator report and roughly 1 TB compressed. [LARES processed release v2](https://zenodo.org/records/23171473), CC BY 4.0 for that release. | 500 of 1,000 hosts collected. The operator documentation gives scenario context. [PIDSMaker](https://ubc-provenance.github.io/PIDSMaker/guide/datasets/) explains the event labels, duplicated flow records and partial label coverage. [LARES](https://github.com/TristanBilot/lares) aggregates into time windows. | A later flow-level study with an independently fixed matching specification. Derived labels do not convert aggregated edges into exact logon lineage. |
| [AIT-LDS v2.1](https://zenodo.org/records/19483937), CC BY-NC-SA 4.0. | Eight simulated networks with normal activity and line-level labels generated by rules. The project's limited Fox screen found no qualifying labeled remote SSH decision. This result says nothing about all other sites. | Evaluate line or stage coverage, subject to label-rule leakage. The schema does not directly supply predecessor IDs. |
| [CAM-LDS](https://zenodo.org/records/18861762), [paper](https://doi.org/10.1007/s10207-026-01318-x), and [AttackMate evaluation](https://zenodo.org/records/19810174). CC BY 4.0. | CAM-LDS includes six runs of its third scenario, timing labels and system logs. Normal user simulation is off. Extracts can repeat events assigned to several techniques. The related evaluation release contains execution timelines and recorded hosts. Neither description supplies confirmed ordered logon IDs. | Small-scale temporal alignment checks. Do not estimate enterprise false alerts from idle backgrounds or treat technique membership as independent lineage. |
| [AInception](https://zenodo.org/records/17659656), CC BY 4.0. | Eight SL300 variants have multi-day Windows, network and simulated user activity. Archive sizes range from approximately 9.7 to 21.1 GB per variant. Labels and alert graphs are available selectively. Metadata alone cannot verify exact login attribution. | High-priority future screen of publisher documentation and clock alignment if resources permit. No result is claimed here. |
| [NRC Azure Hopper adaptation](https://doi.org/10.4224/40003549), [DataCite metadata](https://api.datacite.org/dois/10.4224/40003549), Open Government Licence – Canada. | A distinct cloud simulation. The institutional repository returned maintenance HTTP 503 during this review. No file-level evidence established host-to-host lineage, and cloud principal-to-resource events need their own mapping. | Keep as an unverified lead. |

For releases without verified redistribution terms above, retain source links, retrieval version, hashes and aggregate results. Public access alone does not identify the applicable data licence. Documentation screens are not empirical evaluations. I did not download new large archives.

## What comparisons in recent work actually measure

* [Ho et al., Hopper, USENIX Security 2021](https://www.usenix.org/conference/usenixsecurity21/presentation/ho) infer the actors behind login paths. Their enterprise evaluation mixes one red-team campaign with generated scenarios. Attack detection and alerts per day answer a different question from strict equality of all event IDs.
* [NetGuardian, evaluation §VI and Table III](https://dartlab.org/assets/pdf/netguardian.pdf) reports rank of documented attack routes in blended and OpTC traffic, with manual time and endpoint matching. Its node-based errors motivate an explicit route endpoint separate from event precision and exact login sequence retrieval.
* [Larroche, 2026](https://arxiv.org/abs/2607.29390) identifies the sensitivity of reported LANL and OpTC results to preprocessing and labeling. Report unconditional denominators, clock-order rules, all filtering and the effect of thinning earlier history. A retained-panel threshold of 1,000 per million does not demonstrate that workload on an unthinned enterprise stream.
* [MotifTrace, 2026](https://doi.org/10.1186/s42400-026-00651-x) ranks provenance paths within stages and merges through shared entities. Its units include processes, files and hosts. A coherent investigation summary can help an analyst even when exact ordered login evidence remains missing.
* [Al-Ghanimi, 2026](https://map.researchcommons.org/mjcs/vol6/iss1/8/) reports a synthetic ablation in which identity-based comparators outperform a full TGN. Use a cheap pair-recurrence or identity baseline and a history tree on the same split, with explicit tie treatment. Comparisons to that article's numerical results would require identical data and objectives.

## Minimum experiment worth adding

For the existing exact simulated labels, report per-family counts for total references, fully observed references, all constituent edges admitted to review, sequences generated, and exact sequences surfaced. Include first alert, last required observation and actual review availability separately. Run the same score-free and learned ranking controls on identical candidate inventories. State when one review covers a pair, a whole route or an individual event. Include a baseline that breaks same-score ties by stable opaque identifiers. Use incident or network-draw replication rather than treating multiple model seeds on the same reference as independent incidents.

For the public case use the small table above with the already established ±60 s primary interval and the zero-padding result alongside it. This shows that a flow can make a host route observable even where login records are missing. The LANL joint model adds historical context to existing logons, so its architecture cannot supply missing logon events. A detector that also proposes stand-alone flow edges would answer a new question and would need its own matching, budget and validation rules.

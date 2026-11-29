# External authentication evidence audit

The tested external route comes from PicoDomain's operator workbook. Three successive source/destination host pairs have documented action and callback times. The source provides no authenticated-session record IDs for those transitions. The route was already known to the project. This is a retrospective reanalysis of that held-out capture, with no additional independent site or prospective blinding.

| Candidate | What the producer provides | Qualification |
| --- | --- | --- |
| [PicoDomain](https://github.com/iHeartGraph/PicoDomain/tree/4581111701c78bdad42275b1b37e4e0a45ef368f) | Local operator workbook (18,648 bytes) and Zeek archive (16,041,921 bytes). The pinned adapter verifies both hashes. | Eligible for timed route observability. No event-level causal authentication pairs. |
| [LANL multi-source](https://csr.lanl.gov/data/cyber1/) | Enterprise authentication and independently identified individual red-team events across 58 days. | Positive event annotations omit predecessor IDs. Treating adjacent positives as a chain introduces new truth. |
| [AIT-LDS v2.1](https://zenodo.org/records/19483937) | Eight recorded simulated enterprise testbeds. Individual log-line references carry labels and labeling rules. Full and packet-capture-free archives available. The publisher reports 26 GB unpacked for the complete Fox testbed. | Published label schema provides no predecessor authentication ID. Documentation screening only. Raw cross-host adjudication remains open. |
| [NRC LMDG](https://doi.org/10.4224/40003589) | Local label archive (12,114 bytes). Project inventory records 2,121 labeled rows across 29 trial triples. Host archive advertised at 3,246,200,798 bytes. | Zero 4624/4625 rows among labels. Four 4648 rows indicate explicit credential use. Resolving operations to confirmed target logons requires additional evidence. |

## Measurement

From the repository root run `.venv/Scripts/python research/journal_external/pico_overlap.py` with libarchive bsdtar available. Compare stdout to `pico_overlap.json`. The adapter verifies the pinned raw inputs. The script indexes all admitted successful authentication and completed TCP observations before reading the reference. It uses the existing directed endpoint rule and inclusive action-to-callback interval padded by 60 seconds at each end. All results use completed records.

Successful authentication matched 1/3 documented hops with 2, 0 and 0 eligible rows. Each window contained two successful authentication observations across all directed host pairs. Completed TCP matched 3/3 hops with 2, 2 and 1 rows, out of 4, 10 and 5 rows across all directed pairs. The two NTLM rows on the first hop overlap regular activity. Time and endpoint overlap establishes neither the initiating process nor session attribution.

As a descriptive sensitivity check, shift all three windows together by exactly one calendar day in either direction. The previous day contained zero endpoint matches in all three windows in both modalities. Only the first following-day window fell within the observed timestamp span for each modality, and it contained zero matches. Exclude the other two windows when interpreting coverage. These controls are sparse and cannot estimate a false positive rate. A span check does not establish continuous capture health.
## New external production RPC transfer test

Alibaba's v2021 release contains production service-call graphs sampled at 0.5%. Its documentation defines the upstream and downstream service identifiers, millisecond timestamps, caller-side positive RPC response time, trace identifier and hierarchical RPC identifier. Dropping the final period-delimited RPC identifier component gives the immediate parent key within the same trace. This is an externally recorded transaction reference. The dataset supplies no authentication status, account identity or incident labels for this experiment. [Publisher documentation](https://github.com/alibaba/clusterdata/tree/master/cluster-trace-microservices-v2021)

The fixed slice uses the first 1,048,576 compressed bytes of the publisher's first call-graph shard (161,892,812 bytes). The archive prefix contains 37,705 complete CSV rows. The adapter admits 4,593 RPC observations with positive caller-side response time and two distinct fully identified service endpoints. Recording a positive round-trip time does not establish successful application execution. For compatibility with the frozen proposal engine these observed responses activate its success gate. Authentication type is unknown, principal is null. Predictions see only opaque event IDs derived from hashed row ordinals, projected service endpoints, timestamps and constant protocol/outcome inputs. The ten blocks are consecutive 30-second periods of the first five minutes. The byte slice is clustered in source order and is not a random sample of all service requests.

The original frozen software seals proposal and queue checksums before the evaluator reads the hierarchy. Native and calibrated use the existing scores and route cap of one. Shortest gap orders the same candidates by strict positive time gap and candidate ID with the same route cap. All three receive five reviews per block. Among 1,537 uniquely resolvable publisher parent links in the admitted rows, 107 returned to the original source, 10 had a mismatched intermediate service, 63 had tied timestamps, and 12 had reversed timestamps. All 1,345 remaining comparable links appeared among 41,889 proposals. Parent links missing from the sampled prefix, excluded communication types and duplicate observations are outside this denominator.

| Method | Verified parent pairs in 50 reviews | Matching parent keys with ambiguous record IDs |
| --- | ---: | ---: |
| Native | 6 | 0 |
| Calibrated | 0 | 0 |
| Shortest gap | 41 | 3 |

These counts establish negative transfer of the fixed calibrated ranking on this particular RPC slice. The shortest-gap comparator was added after the first native/calibrated readout. This exploratory test covers one trace shard, one mapping of responses to model inputs, and one organizational workload. Ten adjacent blocks do not establish organization-level variability.

Run `.venv/Scripts/python research/journal_external/alibaba_rpc.py` from the repository root to reconstruct passive inputs, score, seal, and evaluate. Use `--download` to reacquire the byte prefix directly. The script pins its SHA-256 and the original scorer checks the frozen model digests. The JSON report includes ledger hashes and per-block counts. The first native/calibrated replay and the second replay with the gap comparator agreed on the aggregate and blockwise model results.

## Predesignated one-hour-later slice

Before the shard-12 download, the replay specification in `alibaba_followup_protocol.json` fixed the byte prefix, exclusion and tie rules, three methods, 30-second windows and budget. Its SHA-256 was recorded in the study chat before acquisition. This is a local design seal, not a public preregistration. The follow-up uses the same cloud environment from relative minutes 60 to 65. It checks trace identities across every complete raw row in both slices before scoring and uses a file-specific observation ID namespace. The 950 discovery and 861 follow-up trace IDs were disjoint. No overlapping trace or trace/RPC key required removal.

| Shard | Raw rows | Admitted RPC rows | Eligible direct links proposed | Proposals | Native hits / 50 | Calibrated hits / 50 | Shortest-gap hits / 50 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 (exploratory) | 37,705 | 4,593 | 1,345 / 1,345 | 41,889 | 6 | 0 | 41 |
| 12 (fixed follow-up) | 42,412 | 4,058 | 958 / 958 | 25,652 | 3 | 0 | 32 |

On shard 12, 113 of 1,136 unique publisher links returned to the source, 55 had tied timestamps, and 10 were reversed. The native and shortest-gap queues also contained two and six matching hierarchical keys with ambiguous observation IDs, respectively. These earned zero exact credit. The calibrated queue contained none. These are two distinct trace populations from one producer's sampled service workload.

The signed `rt` field and the ranking gap are distinct. The producer reports positive RPC response times at the upstream service from request send until reply receipt and negative times at the downstream service for its corresponding interval. The adapter keeps only strictly positive `rt`. Rank time uses the recorded millisecond timestamp on the caller-side rows. The gap equals the second row's timestamp minus the first row's timestamp. No carried-over response time or timestamp perturbation changes its sign. The script removes the leading 512-byte tar header and the trailing partial record on each prefix.

Run `.venv/Scripts/python research/journal_external/alibaba_followup.py` (optionally with `--download`). The JSON records both pinned source hashes, the design digest, the overlap audit, queue hashes and all ten block outcomes. Digests were generated on Windows; text newline translation can affect file-level hashes across platforms.

## Where reference links left the queue

A separate replay of both raw inputs matched the sealed event, candidate and queue hashes in each published receipt. Within the set of uniquely resolvable links that pass endpoint and timestamp eligibility, no link was lost at proposal. Selecting one occurrence per directed three-service route per block removed many true parent pairs; the subsequent five-review budget removed additional represented pairs.

| Slice | Ranker | Eligible and proposed | Verified links among all route representatives | Verified in review budget |
| --- | --- | ---: | ---: | ---: |
| 0 | Native | 1,345 | 168 / 676 | 6 / 50 |
| 0 | Calibrated | 1,345 | 169 / 676 | 0 / 50 |
| 0 | Shortest gap | 1,345 | 363 / 676 | 41 / 50 |
| 12 | Native | 958 | 127 / 632 | 3 / 50 |
| 12 | Calibrated | 958 | 141 / 632 | 0 / 50 |
| 12 | Shortest gap | 958 | 280 / 632 | 32 / 50 |

Run `.venv/Scripts/python research/journal_external/alibaba_attrition.py` to score both datasets afresh, verify both archived queue seals and reconstruct the loss counts recorded in `alibaba_attrition.json`.

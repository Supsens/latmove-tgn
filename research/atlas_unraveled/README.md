# Unraveled transfer across all 14 authentication exports

**All six frozen LANL fits missed all 27 eligible stage tags.** Each raised 765–930 alerts on 3,448 sign-ins. The first tag ranked between 3,093 and 3,228, depending on the fit. Every alert was a successful Windows sign-in identified by workstation name alone. No eligible tag had an explicit source address distinct from the capture host.

This follow-up covers all eight SSH and six Windows Security text exports in the [original inclusion plan](../../results_final_delivery/unraveled_shadow/PLAN.md) at [the publisher's pinned commit](https://gitlab.com/asu22/unraveled/-/tree/d2ea90055d82fa448ab20588a13e3ec8bfd74816/data/host-logs). The scope excludes other providers and telemetry. The [earlier ten-file study](../atlas_public/README.md) remains unchanged. The [extension protocol](design.json) was fixed before new scores were examined. The earlier results were known, and the first two omitted files had been inspected for formatting and missing annotations. This is a follow-up on a semi-synthetic benchmark with shared examples. It cannot supply independent incident confirmation or establish performance on verified remote transitions.

## Retrieval on the complete eligible queue

The positive target is the publisher's `Lateral Movement` stage on one authentication. All other usable stages form the reference class, including other malicious activity. An unmatched alert may still warrant review. The tag fraction is 27/3,448, or 0.7831%. Each fit uses its original inclusive cutoff, the 100th highest of 100,052 LANL validation scores. We made no fit, threshold or feature selection on Unraveled.

| Fit | Average precision | ROC AUC | Alerts | Tagged alerts | First tagged rank |
|---|---:|---:|---:|---:|---:|
| Auth 42 | 0.004125 | 0.020570 | 789 | 0 | 3,182 |
| Auth 43 | 0.004236 | 0.042277 | 850 | 0 | 3,228 |
| Auth 44 | 0.004144 | 0.026395 | 930 | 0 | 3,149 |
| Joint 42 | 0.004135 | 0.024219 | 765 | 0 | 3,150 |
| Joint 43 | 0.004227 | 0.041692 | 778 | 0 | 3,166 |
| Joint 44 | 0.004162 | 0.031342 | 925 | 0 | 3,093 |

The three-fit means for average precision (AP) were 0.004168200 for authentication only and 0.004174867 for joint training. The [full table](results/runs.csv) includes 23 overlapping views of these same six runs. Each AP averages precision at the end of the complete tied score tier of each positive. ROC AUC awards half credit to tied pairs. Both metrics are omitted when either class is absent. Ranks start at one, with the highest score first. All subgroup filters apply after scoring with the complete eligible histories.

### What the additional four files change

The nine earlier clocks reproduce all 1,992 normalized events and their tags, plus the prior ranking, tie and alert bitmaps for all six fits. Mean AP on that subset was 0.007327657 for authentication only and 0.007349733 for joint training. The four additional Windows files supply three more clocks with 1,456 eligible sign-ins. All are successful, including 1,428 with unresolved names and 28 local records. None bears the target stage. The extension adds 527–652 unmatched alerts per fit. It changes the ranking denominator without adding positive examples. AP and ROC AUC on the added clocks alone are undefined.

| Evidence from source and capture host | Eligible | Tagged | Interpretation |
|---|---:|---:|---|
| Explicit, distinct addresses | 1,079 | 0 | All are successful SSH records. No fit alerted. |
| Local | 50 | 4 | Three tagged SSH successes and one tagged Windows failure. |
| Unresolved workstation name | 2,319 | 23 | All 23 tags were failed Windows attempts. A name may alias the capture address. |

These categories partition the [eligible counts](results/counts.csv). The broader unequal-token view combines the first and third groups. Distinct text identifiers cannot establish a distinct physical source. All 27 tags fall on two host clocks. They cannot be treated as independent incidents or evidence of successful remote movement.

## From source exports to the denominator

Each [source record](sources.json) contains the hash of the publisher path, Git blob ID, SHA-256, byte count and previous intake counts. The 14 files total 169,191,756 bytes. The original inventory was drawn from the project's prior intake receipt, whose digest is recorded in the source manifest. Acquisition used only the two designated GitLab repository trees and pinned public text exports, one request at a time. At replay each source must match its original length, both digests, path hash, header, CSV record count and Windows logon-ID counts.

| Normalization step | Count | Unit |
|---|---:|---|
| CSV records excluding headers | 232,682 | File records before overlap handling |
| Outside authentication rules | 186,435 | File records |
| Candidate records | 46,247 | 1,083 SSH and 45,164 Windows |
| Missing usable stage | 708 | All Windows 4625, before overlap handling |
| Stage present, no usable source | 40,972 | Before overlap handling, including 88 tagged copies |
| Eligible before overlap handling | 4,567 | Including 50 tagged copies |
| Duplicate eligible role copies removed | 1,119 | Including 23 tagged copies |
| Eligible after merging | 3,448 | 1,083 SSH and 2,365 Windows, including 27 tags |

1. Accept SSH server authentication successes or failures with an explicit source address, or Microsoft Security-Auditing 4624/4625 with a source address or a usable workstation fallback. The capture filename supplies the receiving host. Address normalization handles mapped IPv4 and sends explicit loopback to the capture host. Missing or unusable sources never create a model input.
2. The four annotation fields occur at the end of the CSV record, inside the opening line of the quoted multiline Windows message, or both. Of the Windows candidates, 29,443 have inline labels alone, 523 have trailing labels alone, 14,490 have both, and 708 lack a usable primary stage. Remove recognized repeated annotations from message content. Quarantine conflicting stages and exclude missing stages, including from history. The [file audit](results/files.csv) found no malformed candidates or stage conflicts.
3. Merge the role exports of each capture host on canonical annotation-stripped message, event ID and time, matching repeated copies by occurrence number within the export. This preserves same-export repetitions. No overlapping pair disagreed on stage. The [host audit](results/cohorts.csv) also counts missing-source records separately. After removing 12,296 overlapping copies, 28,676 such events remain. **45 distinct tagged Windows successes** lacked a usable source after 43 duplicate tags were removed. They never entered scoring or history. This exclusion materially limits what can be inferred about successful activity. The missing-stage count is a file-record count only.
4. Start each of the 12 clocks cold. Timestamps lack a documented shared offset. A fixed 2021 coordinate preserves host-local elapsed seconds. The index uses only the latest four earlier incident messages per endpoint, with all reads in a second preceding its writes. Earlier ties at the cap use encoded content and role. No cross-host order, incident chain or warning time is inferred.
5. Reuse the frozen [LANL fits](../atlas_joint/results/receipt.json), training vocabulary and original Windows category mapping. SSH maps to `SSH` and `RemoteInteractive`. Addresses and names index the history and determine self-loops. No raw identity, username, annotation, cohort or source-resolution flag enters the neural inputs. Both current and prior records have four zero flow fields because the target supplies no linked flows. The joint fits therefore face missing telemetry. A near-equal AP here cannot establish the value of a flow stream when present.

## Independent checks and replay

The [score ledger](results/scores.csv.gz) groups identical cohort, source resolution, success, label and six-score combinations with counts. Its 3,406 rows omit original chronology, endpoint keys, user identifiers and raw logs. The [receipt](results/receipt.json) records the input and output hashes and software versions. The standard-library verifier expands the counts, reconciles source and overlap totals, computes all 138 metric rows by binary search, checks thresholds and the previous ten-file results, and verifies the [summaries](results/summary.json). It cannot reconstruct endpoint joins or scores from raw sources. Run these commands at the project root.

```powershell
python -B research/atlas_unraveled/verify.py
python -B research/atlas_unraveled/retention/verify.py
```

The [retention supplement](retention/README.md) uses this same 3,448-row queue and separate evidence. The full raw replay requires the project's pinned model artifacts, the earlier normalized ten-file Parquet for parity, and a verified private cache. `$cache` is an isolated `tracepoint-atlas-unraveled-*` directory under the system temporary directory containing `paths.json` and 14 verified files. Only `fetch.py --directory $cache` contacts the publisher. It stops on HTTP errors or exhausted limits. With an existing cache use only the offline commands below. Keep source logs outside the research and delivery trees.

```powershell
$out = Join-Path $env:TEMP ("tracepoint-atlas-unraveled-" + [guid]::NewGuid())
.venv\Scripts\python.exe -B research/atlas_unraveled/score.py --directory $cache --out $out
python -B research/atlas_unraveled/verify.py --folder $out
$env:ATLAS_UNRAVELED_CACHE = $cache
.venv\Scripts\python.exe -B research/atlas_unraveled/test_unraveled.py -v
```

The test suite uses fixtures and both local ledgers. Setting the cache variable adds two temporary replays that compare every output byte to the corresponding release. Exact hashes can depend on the numerical and compression libraries.

For later comparisons with separate weights, the main CLI stays pinned. The in-memory helper takes a training vocabulary, a dictionary of fitted CPU models and a matching dictionary of rules with `threshold` and `threshold_semantics` (`inclusive` or `strict`). Use `flow_columns=4` for width `vocab.width + 4` and `flow_columns=0` for `vocab.width`. The caller chooses a separate destination for any new results.

```python
from research.atlas_unraveled import normalize, score

_, _, clocks = normalize.load(cache_path)
rows = score.compare_fits(clocks, vocab, models, rules, flow_columns=4)
score.table(other_directory / "runs.csv", rows)
```

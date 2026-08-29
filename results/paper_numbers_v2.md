# v2 numbers — real LANL dump, strict chronological protocol

Every figure below comes from the public LANL *Comprehensive Multi-Source
Cyber-Security Events* dump (doi:10.17021/1179829), streamed from the mirror and
sampled with `scripts/stream_lanl.sh`. Nothing is synthetic; nothing is
class-balanced.

## Slice

| | value |
| --- | --- |
| events | 3,242,208 (2,417,179 auth + 825,029 netflow) |
| hosts (nodes) | 13,986 |
| red-team labels | 706 of the 749 in `redteam.txt` |
| time span | t = 64,491 … 2,599,989 s (~30 days) |
| split | `strict_time_splits` 50/20/30 — **one wall-clock boundary for every event** |
| train / val / test | 1,621,105 / 648,443 / 972,660 events |
| positives per split | 513 / 118 / 75 |
| test base rate | **0.0077%** (75 in 972,660) |
| leak check | 0 test positives precede the first test negative |

Boundaries: train ends at t=1,098,971, val ends at t=1,344,946.

## Detection (test split, threshold fitted on validation only)

| Metric | Value |
| --- | --- |
| PR-AUC (AP) | **0.00486** |
| Lift over a random ranker | **~63×** (0.00486 / 0.0000771) |
| ROC-AUC | 0.926 |
| Precision | 0.0062 |
| Recall | 0.307 (23 of 75) |
| FPR | 0.38% (3,705 FP) |
| Threshold | 0.615 |

4 epochs, batch 256, memory 64, Adam 1e-3, ~66.5k parameters, CPU only.

### This is lower than v1's headline and that is the point

v1 reported PR-AUC 0.0284, but on the **legacy label-aware split**, which is not a
valid temporal protocol: positives were cut at 50/70% of the label sequence while
negatives were cut at 70/85% of the event sequence, so the two boundaries fell at
different wall-clock times. 165 of that split's 212 test positives occur before
*every* test negative, and the training set contains benign traffic recorded after
the attacks it is scored on.

`results/split_leak_ablation.md` retrains the identical model on both splits with
one seed. Raw AP is 4.2× higher on the legacy split — but its test base rate is
also 5.7× higher, and normalised as lift over random the strict split is actually
*better* (92× vs 68× in that 3-epoch run). The correct statement is therefore:

* the legacy number is **not comparable** to anything, in either direction;
* **v1's 0.0284 and v2's 0.00486 must never be put in the same table**;
* ranking quality per unit of base rate did not degrade under the honest protocol.

The strict split costs 631 of 706 labels because LANL's campaign is front-loaded
(median label at ~45% of the stream). That is an unavoidable tax: a strict cut
cannot invent attacks in the future.

## Real-time engine (`scripts/bench_realtime.py`)

Single-event `score` + `observe`, one at a time, exactly as the console does:

| Metric | Value |
| --- | --- |
| Throughput | **625 events/s** (single-threaded CPU) |
| Latency p50 | 1.54 ms |
| Latency p95 | 1.68 ms |
| Latency p99 | 2.20 ms |
| Nodes in memory | 13,986 |

The v2 checkpoint stores *warm* node memory captured at the test boundary, so the
console starts scoring live traffic with no warm-up pass.

## Caveats

Single seed, no confidence intervals — at 75 test positives one detection moves
recall by 1.3 points, so treat recall as ±10 points. One red-team campaign, one
dataset. The operating point (3,705 false positives) is still far from
deployable; a fixed daily alert budget is the next fix. Authentication edges fill
only 2 of 6 feature slots. Every event absent from `redteam.txt` is assumed
benign, so precision is a lower bound.

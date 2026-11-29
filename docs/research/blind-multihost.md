# Blind multi-host test: did the temporal model find the path?

**No model recovered the first hop or the complete labeled path at either operating point.** The held-out source was the entire PicoDomain testbed. This result measures a specific operating failure; one campaign cannot establish equality or superiority between architectures.

For your mentor, open the [one-page paper supplement](../../paper/blind-multihost/PicoDomain-Holdout.pdf) or its [editable LaTeX source](../../paper/blind-multihost/PicoDomain-Holdout.tex). The previously delivered main manuscript is unchanged.

## What the benchmark measures

The [PicoDomain authors](https://arxiv.org/abs/2008.09192) published [the operator's log and passive Zeek capture](https://github.com/iHeartGraph/PicoDomain/tree/4581111701c78bdad42275b1b37e4e0a45ef368f). Their log records three executed pivots on July 20, 2019, with origin, target and callbacks. The scored reference is:

**HR-WIN7-1 → HR-WIN7-2 → RND-WIN10-1 → RND-WIN10-2.**

This is the four-host day-2 segment, not the initial foothold or an assumed path to the domain controller on day 3. Red Activity rows 19–20, 36–37, and 39–40 give the action and callback clocks. The [authors report manual timing accurate to one minute](https://arxiv.org/pdf/2008.09192); matching uses those intervals plus that uncertainty on each side. There are no attacker-linked Zeek session IDs for these three pivots in this reference. Background sessions can therefore be compatible with a hop without being the attack.

The three models were trained previously using LANL and one separately published synthetic enterprise dataset. The weights, category vocabulary, hybrid stack and alert thresholds were frozen before this site was scored. No host IDs, path IDs, red-team labels or target-fit calibration entered inference. This is a **model-blind, whole-site holdout**: reference curators could see the published operator log. It is not a prospective field trial, double-blind experiment, or proof of novel attack-family generalization.

The primary comparison applies each model's threshold as learned on source validation. The second comparison ranks exactly the top 1% (rounded up) of eligible observations for retrospective analyst review. A first-hop hit needs a selected observation on the first directed edge in its time interval. Full recovery requires one proposed chain of exactly the correct length, direction, order and per-hop times. The proposed chain must arise from the selected stream, never from handing the model the correct hosts or the campaign grouping. See the [locked protocol](../superpowers/plans/2026-11-25-blind-multihost.md) and the [observability addendum](../superpowers/plans/2026-11-25-blind-observability-addendum.md).

## Results

At the frozen alert thresholds, **all three models issued zero alerts** in both PicoDomain views. At the equal review budget:

| Input and model | Selected events | Paths sent for review | First hop | Exact three-hop path |
|---|---:|---:|---:|---:|
| Authentication · history-feature XGBoost | 17 / 1,678 | 16 | 0/1 | 0/1 |
| Authentication · TGNN | 17 / 1,678 | 10 | 0/1 | 0/1 |
| Authentication · TGNN + XGBoost | 17 / 1,678 | 13 | 0/1 | 0/1 |
| Completed TCP · history-feature XGBoost | 36 / 3,517 | 0 | 0/1 | 0/1 |
| Completed TCP · TGNN | 36 / 3,517 | 0 | 0/1 | 0/1 |
| Completed TCP · TGNN + XGBoost | 36 / 3,517 | 0 | 0/1 | 0/1 |

**Why the distinction matters:** in authentication telemetry, the three hops had **2, 0, 0** compatible events. Even reviewing every admitted authentication event could not recover this complete path. The first-hop candidates belong to a regularly recurring NTLM pair; matching them would establish a host/time match only. We did not treat Kerberos ticket issuance as proof of login at the destination. In the secondary transport view there were **2, 2, 1** compatible flows; these make the directed route observable, but no model selected the first hop or produced the path. The second run treats TCP completion as network evidence, not authentication success; it is a modality shift, not another independent site.

The event-rank tables explain why a threshold tweak alone is not a supported fix. For example, under TGNN the best first-hop-compatible NTLM event tied at ranks **687–698 of 1,678**, far below the 17-event queue. XGBoost's corresponding tie spanned 29–1,020 and the hybrid's 201–945. These are score tie intervals, not three alternative claims of an exact rank. No threshold was changed after seeing them.

As a separate local pipeline check, the existing AuthChain v2 future block contains 1,255 events and 120 ordered synthetic attempted paths. Of those, 101 have every hop marked successful; 19 have a failed final attempt and were excluded from completed-path recall. All 101 completed paths have recorded evidence for every hop. All three models had 0/101 first-hop and 0/101 exact-path hits both with frozen thresholds and when reviewing the top 12 eligible events. Do not pool these observations with the independently published testbed.

## Reproduce and inspect

Double-click **[Rebuild-Blind-Multihost.cmd](../../Rebuild-Blind-Multihost.cmd)**. It checks the original source hashes, fetches the two pinned public PicoDomain files only if missing, and restores the existing fitted weights. If the outputs are removed, the same command regenerates them under **results_final_delivery/blind_multihost_v1**. Keep the model bundle and original AuthChain fixture. With the cached raw files, no cloud login, training or network access is required. To demonstrate regeneration without deleting anything, run `Rebuild-Blind-Multihost.cmd --out .build\mentor-blind-replay` from the project directory. This experiment is separate from the SOC console and the prior paper's archive.

The Windows launcher was run twice, once against a new empty output location. SHA-256 matched for all **18 files** across the two public views and the local control (including every event score, shortlist, ground-truth audit and comparison CSV).

All 16 focused scorer, adapter and eligibility checks passed in a fresh process. A full-project run started while the review-queue reporting change was being made: 534 passed, 16 skipped, and the already-loaded version of `test_sealed_proposal_receipt_accepts_model_probability_arrays` failed on the now-blank frozen tie field. That exact test and its frozen-policy regression both passed when rerun from the final files. This is not a claim of a single all-green full-suite invocation.

| File in each dataset output | Use |
|---|---|
| `comparison.csv` | All three arms × both policies, denominators, alert counts, path counts and recall |
| `hop_ranks.csv` | Best compatible observation per hop, expressed as a tied-rank interval |
| `event_scores.parquet` | Label-free scored telemetry for every admitted event, not only the selected queue |
| `proposals.json` and `prediction_receipt.json` | Ranked event/path row indices plus hashes of predictions, protocol, adapter and model receipt, written ahead of truth matching |
| `truth_audit.json` | Independent reference, observed/selected evidence for each hop, any matched path IDs |

Open [authentication comparison](../../results_final_delivery/blind_multihost_v1/picodomain/comparison.csv), [transport comparison](../../results_final_delivery/blind_multihost_v1/picodomain_transport/comparison.csv), [synthetic control](../../results_final_delivery/blind_multihost_v1/authchain_v2_control/comparison.csv), or the [source/visibility receipt](../../data/external/blind_pico/coverage.json). “Unmatched” means not matched to this independently documented reference; it does not certify every other proposal benign.

In the CSVs, `boundary_ties` and `chosen_at_boundary` describe the retrospective 1% event-ranking boundary; these fields are blank for the frozen threshold. Ties at the 1% boundary were resolved deterministically. No first-hop-compatible observation tied across that boundary in either public view. On the original 59,081-event source calibration fold, TGNN and XGBoost each selected 59 events; the hybrid already selected zero because its strict tied-score cutoff could not meet the budget inclusively. Its silent frozen threshold therefore cannot, by itself, be attributed to the site change.

`all_hops_observable` counts references with at least one compatible observation per hop; in general that is an upper bound, not proof they can be joined. Here the PicoDomain intervals are disjoint, ordered, and within the 24-hour gap limit. The NTLM records are retrospective: Zeek attaches the negotiation time, while the outcome arrives later. Flow end time is also an estimate from start plus recorded duration. Neither replay measures seconds-to-alert or guarantees those fields were available at the listed instant.

**Additional source screened, not counted:** Canada's [NRC LMDG release](https://nrc-digital-repository.canada.ca/eng/view/object/?id=8bcb7319-5433-4690-8b32-d33c27664237) documents 35 multistage attacks. The published small labels archive examined here contains 74 CSVs and 2,121 step-labeled Security events. It includes no 4624/4625 labels or directed host pairs, and four 4648 credential attempts are not completed remote logins. This is a finding about the labels archive, *not* a claim that the raw host logs lack logons or that the dataset has no usable ground truth for other tasks. We did not count its process labels as ordered authentication paths. [Label inventory](../../data/external/blind_public/label_inventory.json).

We also screened the complete [SIM-001 public simulated campaign](https://huggingface.co/datasets/gregalr/cyber_simulation_json_format) without scoring it. The archive contained 8,062,399 JSON lines. Four campaign-tagged successful Windows logon records had distinct endpoints, but none of their destinations became the source of a later qualifying hop. Multiple destinations from a source do not make a path. [Screening receipt](../../data/external/blind_greg/eligibility.json).

## Implication for the project

The title is a research question, not a promise that TGNN wins. This test supports a concrete distinction: supervised event scores alone did not recover the documented pivots at the given analyst budget. For the prototype, display “observed authentication,” “network-only corroboration” and “missing evidence” separately; do not draw a confirmed attack line across a sensor gap. For a follow-up experiment, develop a multi-sensor TGNN and a matched multi-sensor XGBoost on **development sites only**, use a path-level training objective there, freeze them, then evaluate on a different untouched site with event-linked ground truth for multiple campaigns. PicoDomain is now a reported test, not a fresh confirmatory target for retuned models.

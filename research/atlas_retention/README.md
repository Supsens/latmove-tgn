# How much does LANL retrieval depend on retaining earlier tagged sign-ins?

**Removing the 700 tagged records from future history reduced mean average precision from 0.652910 to 0.017185.** Every test record remained in the queue. Removing just the 50 test-period tagged writes gave 0.010416. Both interventions eliminated every tagged alert in all three frozen fits. The same untagged alerts remained. Suppressing the 650 earlier training and validation tags alone left mean AP at 0.653553.

This experiment uses the same outcome-enriched [LANL partitions and authentication-only fits](../atlas_joint/README.md) throughout. It isolates a dependence of these saved scores on which earlier observations remain available. It cannot estimate how much of the result would survive retraining, restoring omitted traffic, moving to a different network or observing independent incidents. A tag means a retained red-team annotation match. Untagged events have unknown incident status.

## Fixed test queue

The queue contains 250,050 events including 50 tags. Each fit retains its original vocabulary, weights and threshold. The [design](design.json) was fixed before scoring the new deletion conditions. The original performance and source recurrence were already known. We checked whether the proposed matching strata contained enough eligible rows before fixing the design.

| Suppressed future writes | Count | AP, seed 42 | AP, seed 43 | AP, seed 44 | Mean AP | Tagged alerts by fit |
|---|---:|---:|---:|---:|---:|---|
| None | 0 | 0.643269 | 0.665373 | 0.650088 | 0.652910 | 34 / 37 / 34 |
| All tagged | 700 | 0.011743 | 0.027053 | 0.012758 | 0.017185 | 0 / 0 / 0 |
| Pretest tagged | 650 | 0.641603 | 0.665870 | 0.653187 | 0.653553 | 34 / 37 / 34 |
| Test tagged | 50 | 0.008558 | 0.014449 | 0.008242 | 0.010416 | 0 / 0 / 0 |
| Random untagged | 700 | 0.643235 | 0.665294 | 0.650074 | 0.652868 | 34 / 37 / 34 |
| Same class and shift, untagged | 700 | 0.643319 | 0.665377 | 0.650123 | 0.652939 | 34 / 37 / 34 |

The last two rows each average 16 deletion draws within fit. No draw changed a tagged decision. The [summary](results/summary.json) includes ranges. The three fits and multiple masks reuse the same observations. They describe variability under those choices and supply no independent incident count or inferential interval.

### Who had a tagged neighbor?

Each query reads four earlier incident records per endpoint at most. For the full queue, **49 of 50 tags** and **194 of 250,000 untagged rows** had at least one tagged record in those slots. The source pool accounts for most of the concentration.

| Full history | Queries | Prior source tag | Prior destination tag | Both | Prior tagged slots at source | Prior tagged slots at destination |
|---|---:|---:|---:|---:|---:|---:|
| Tagged targets | 50 | 49 | 12 | 12 | 186 / 200 | 23 / 200 |
| Untagged targets | 250,000 | 163 | 44 | 13 | 199 / 991,127 | 50 / 998,894 |

Slot denominators count occupied positions. A prior observation can appear at many queries. Suppressing all tagged writes changed the histories of exactly these 243 exposed rows. It lowered 47 / 46 / 46 tagged scores and worsened 48 / 46 / 46 tagged ranks. Median last tied tag ranks moved from 26.5 / 26.5 / 27 to 1,223 / 467.5 / 1,263. The 196 / 169 / 203 untagged alerts stayed identical. For seed 42, just 194 untagged scores changed, yet 33,279 untagged rows improved their rank and 206,454 lost rank. A competitor's changed score can move an otherwise unchanged event.

Suppressing test tags alone changed 47 tagged and 136 untagged histories. All 47 affected tagged scores fell in every fit. For these three fits, the strong separation depends particularly on writes during the test period. Even the 50 suppressed rows receive scores based on their own earlier retained neighborhoods.

### What the random comparisons control

Each random mask removes 598 training, 52 validation and 50 test writes without replacement. The uniform placebo samples untagged observations by partition. The second also matches the tag counts within each eight-hour interval, defined by floor(timestamp / 28,800), and restricts candidates to successful, distinct-endpoint NTLM Network rows. Every tag has this profile.

| Split | Tags | Distinct tagged sources | Eligible untagged rows of this class | With a tagged source in split | With a tagged destination in split |
|---|---:|---:|---:|---:|---:|
| Train | 598 | 4 | 10,849 | 1 | 10,010 |
| Validation | 52 | 2 | 10,095 | 1 | 5,484 |
| Test | 50 | 2 | 26,298 | 0 | 6,911 |

**There is no comparable source-matched placebo here.** The matched deletions changed 477–561 untagged neighborhoods and zero tagged neighborhoods in each draw. Uniform deletions changed one tagged neighborhood in one draw and none in the other 15. These comparisons check deletion volume, with additional control over time and event type in the matched condition. They cannot separate tag status from source recurrence or reproduce the exposure of the tagged targets. The [support](results/support.csv) and [mask inventory](results/schedule.csv) report both endpoint overlaps.

## Post hoc mechanism check

After seeing the primary results, we examined why removing test writes mattered even though all 200 source slots and 200 destination slots for tagged targets stayed occupied. The [age audit](results/ages.csv) pools earlier tagged messages in those slots. With all writes, the 186 tagged source messages had median age 1,605 seconds. With test tags suppressed, the 162 remaining tagged source messages came from before the test period and had median age 941,571 seconds, about 10.9 days. These are message counts with reuse.

### Crossing message ages and other inputs

For each tagged target, compare full history A with history B after suppressing only test-tag writes. Pair slots at the same endpoint and position in oldest-to-newest order. In the selected scope swap only the log-age channel on slots occupied on both sides. All other fields, including endpoint role, stay with the receiving tensor. The design assigns nonshared slots and any membership or count changes to the other component. All slots were shared by position here. An earlier event's identity changed in 186 of 200 source positions. Its encoded non-age inputs changed in only 27.

| Age channels swapped | Original A | A with B ages | B with A ages | Suppressed B |
|---|---|---|---|---|
| Both endpoints | 34 / 37 / 34 | 0 / 0 / 0 | 33 / 37 / 33 | 0 / 0 / 0 |
| Source only | 34 / 37 / 34 | 0 / 0 / 0 | 33 / 37 / 33 | 0 / 0 / 0 |
| Destination only | 34 / 37 / 34 | 34 / 37 / 34 | 0 / 0 / 0 | 0 / 0 / 0 |

Entries count tagged alerts at the three original cutoffs. Restoring source ages on B yielded 33 / 37 / 33 hits. Of these, 32 / 35 / 32 also met the original cutoff on A. Only the 50 tags were evaluated in these hybrids, so the counts cannot give hybrid AP or total workload.

Write the four columns as a, b, c, d. The age allocation is ((b − a) + (d − c)) / 2. The other allocation is ((c − a) + (d − b)) / 2. These average the two orders of changing factors and sum to d − a. The interaction is d − c − b + a. The [per-tag contrasts](mechanism/contrasts.csv) and [fit summaries](mechanism/summary.csv) apply this separately to the score and pre-sigmoid logit.

| Source-only crossing | Full | Ages changed | Other inputs changed | Test writes suppressed | Age allocation | Other allocation |
|---|---:|---:|---:|---:|---:|---:|
| Mean score | 0.737287 | 0.115575 | 0.703768 | 0.124262 | −0.600609 | −0.012416 |
| Mean logit | 1.665743 | −3.012385 | 0.743577 | −3.849503 | −4.635604 | −0.879642 |

Across the same 50 tags and three fits, the ratio of the source-age allocation to the overall mean decline is **97.97% on scores and 84.05% on logits**. The difference illustrates the dependence on scale. These ratios concern the chosen score contrasts only. They do not decompose AP. Source-only and both-endpoint allocations each describe a different two-factor crossing and cannot be added together. The hybrids may pair an event with a time it never had. They diagnose a model response and provide no causal attribution of real activity.

## Implementation and checks

* **Clock and inputs.** The pinned archive supplies 100,598 training, 100,052 validation and 250,050 test events. State begins empty and continues across strict partition boundaries. Suppressing a write affects only later timestamps. The four most recent surviving incident records refill each endpoint's slots. At earlier tied seconds the original encoder orders observations by encoded content and role. The model sees authentication and logon categories, failure and self-loop indicators, zero flow channels, earlier message roles and log ages. Endpoint keys index history outside the network. No identifiers or reference labels enter the network tensors. Labels determine the retrospective masks, eligibility and evaluation.
* **Ranking.** Thresholds remain the 100th largest validation scores, inclusive. AP is the mean across tags of precision at the end of each tag's complete score group. A rank moves up if that last position decreases. [Runs](results/runs.csv) give both reference classes' score directions, rank movements, gained and lost decisions and ordered score digests. [Tagged ranks](results/tags.csv.gz) retain inclusive tie bounds. [History](results/history.csv) counts earlier tag occupancy separately by endpoint and target label.
* **Compact evidence.** The [ledger](results/ledger.json.gz) contains eligibility and clock-boundary bits, the three original float32 score arrays, sparse score updates and the earlier candidate ordinals needed to reconstruct every potentially changed query. It also contains a slot-count histogram for untouched rows. The verifier checks the pinned original score digests, reconstructs masks, excludes same-second messages and recomputes all ranks and counts. It cannot derive endpoint equality, completeness of the sparse candidate lists or sensor coverage from these records. The full replay checks the archive and rescores all targets under every schedule. It requires bitwise equality with archived scores wherever the neighborhood is unchanged.
* **Post hoc evidence.** [Inputs](mechanism/inputs.json.gz) include the three pinned networks and paired inputs. A separate Python verifier recomputes 450 four-corner contrasts using standard-library arithmetic. Its tolerance is 10⁻⁵ for scores and 10⁻⁴ for logits. Decisions must agree exactly. During generation, the original encoder independently rebuilt the incident prefix for each tag under both A and B. Both endpoint scores had to match the primary results bit for bit.

### Reproduce

From this directory the first two checks use only standard Python 3.11 or newer and the released files. The browser check also needs the sibling [joint viewer data](../atlas_joint/joint.json) and its [fit manifest](../atlas_joint/results/receipt.json).

```powershell
python -B verify.py
python -B verify_mechanism.py --details
python -B make_browser.py --check
```

[Browser data](mechanism/browser.json) is a separate export outside both result receipts. Run `python -B make_browser.py` to regenerate it. The exporter joins the 50 tags to numeric LANL LogOn ordinals in chronological order, checks every original message against the joint viewer, and exports the authentication-only weights. Each target has a string `id`, zero-based test index `target`, current category codes and two paired histories. A history has source then destination slots. Each slot stores the chronological row index, role, age in seconds and four current-field codes. The chronological row index is distinct from the LANL LogOn ordinal. Models are keyed by seed and carry the original threshold and checkpoint digest. Input checksums are relative to the research directory.

From the project root, a complete rerun uses the archived [inputs and runtime](results/receipt.json) and two CPU threads. The opt-in test rebuilds the primary and [post hoc](mechanism/receipt.json) outputs in a temporary directory and compares all output digests. Different numerical libraries can affect exact byte agreement.

```powershell
python -B research/atlas_retention/verify.py --inputs
$env:ATLAS_RETENTION_REPEAT = '1'
.venv\Scripts\python.exe -B research/atlas_retention/test_retention.py -v
```

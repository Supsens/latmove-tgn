# How much of one PicoDomain route is visible?

On 20 July 2019, the operator documented three successive transitions between four workstations in a controlled laboratory. Successful NTLM records cover only the first transition at every tested tolerance. Completed TCP records cover all three with one minute of padding per side. **Without padding, TCP covers only the middle transition.**

## Aligning the clocks

[Laprade, Bowman and Huang, §VI.A–B](https://arxiv.org/pdf/2008.09192#page=4) describe manually recorded operator times accurate to within one minute and Zeek logs in UTC. The primary interval follows the existing project rule. For each hop it runs from 60 seconds before the action until 60 seconds after its first callback, inclusive. The other widths explore sensitivity. Each comparison requires both directed endpoints to agree.

| Red Activity rows | Pair | Action UTC | First callback UTC | Gap | NTLM offsets | TCP completion offsets |
|---|---|---|---|---:|---:|---:|
| 19–20 | A → B | 15:07:24 | 15:07:47 | 23 s | +19, +19 | +33, +33 |
| 36–37 | B → C | 17:11:20 | 17:11:42 | 22 s | — | +15, +15 |
| 39–40 | C → D | 17:18:29 | 17:18:45 | 16 s | — | +28 |

Offsets are whole seconds from the action for matching rows in the primary intervals. The first and last TCP completions fall 10 and 12 seconds past their respective callbacks on this clock. Equal rounded offsets represent distinct connections. The two matching NTLM records share their respective connection identifiers with the first two matching TCP records, so the streams provide dependent evidence.

## Sensitivity to the time allowance

| Seconds per side | NTLM matches by hop | TCP matches by hop | All TCP rows by window | Compatible TCP triples |
|---:|---|---|---|---:|
| 0 | 2, 0, 0 | 0, 2, 0 | 0, 4, 1 | 0 |
| 15 | 2, 0, 0 | 2, 2, 1 | 2, 4, 4 | 4 |
| 30 | 2, 0, 0 | 2, 2, 1 | 2, 7, 4 | 4 |
| **60** | **2, 0, 0** | **2, 2, 1** | **4, 10, 5** | **4** |
| 120 | 2, 0, 0 | 2, 3, 1 | 7, 12, 6 | 6 |

The windows stay disjoint and ordered. Choosing one matching record per window yields 2 × 2 × 1 = 4 triples at the primary width, all for **one directed host route**. The independent count of every continuous, four-distinct-host triple across these same windows also equals four. NTLM yields zero complete triples at every width.

The workbook supplies the windows and endpoints for this retrospective audit. It does not link particular Zeek records to one another or establish their intent. A completed connection alone cannot establish a successful logon. The project previously examined this segment. No detector ran here, and these counts cannot estimate path recall, precision, alert latency or generalization.

## Reproducibility

**Portable check.** Run `verify.py` with Python 3.11 or later alongside `ledger.csv` and `summary.json`. The standard-library verifier checks the ledger digest, reference times and fixed capture totals, reconstructs the clock rounding, and enumerates triples from every in-window pair at all five widths. The 33 ledger rows cover all retained pairs within the widest windows. The portable files cannot establish completeness outside that selection.

**Full rebuild.** In the source workspace, `build.py` compares both outputs byte for byte by default. Its optional `--write` flag regenerates them. It uses the project's `scripts/blind_pico_adapter.py`, Python 3.11 or later and libarchive bsdtar with 7z support. It requires these local inputs in `data/external/blind_pico/` from the [pinned publisher revision](https://github.com/iHeartGraph/PicoDomain/tree/4581111701c78bdad42275b1b37e4e0a45ef368f).

| Published file | Local name | SHA-256 |
|---|---|---|
| Red Log.xlsx | `redlog.xlsx` | `7d8e197b50cac14d6044da1710113a10762331f6ee87caf82591a551f33e2fd7` |
| Zeek_Logs.7z | `zeek.7z` | `9bf14456ed264b237c111e529d6552980828e7964cc6439b2f6e33659f5aaab0` |

The builder checks both file digests, scans 19–21 July and checks the six UTC timestamps and host mappings against the Red Activity and Normal User Workstations sheets. It retains internal unicast pairs with different endpoints. There are 1,678 explicit NTLM successes across six hosts, zero qualifying Kerberos application successes, and 3,517 normally completed TCP records (Zeek SF) with finite nonnegative durations across seven hosts.

In the ledger, `window` identifies the interval, even when the pair differs. Letters alias hosts. Connection aliases preserve shared Zeek identifiers across streams. The NTLM clock floors the negotiation time, although success becomes known later. The TCP clock rounds start plus duration up to the next whole second, retaining exact integer seconds. `start_offset_us` gives the negotiation or connection start relative to the action in microseconds. `duration_us` applies to TCP only. `offset_s` is the resulting signed second used for matching.

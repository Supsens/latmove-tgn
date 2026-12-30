# Matched corrected-TGN and rarity experiment

The fixed 50:50 rank fusion improved average precision (AP) on all five archived CPU
seeds, from a mean of **0.214336** for corrected TGN to **0.217596** for fusion
(**+0.003261**, or about **0.326 AP percentage points**). The frozen train-only
pair-rarity control scored **0.020783** on the same validation slice.

| Seed | Corrected TGN AP | Pair rarity AP | Fixed 50:50 fusion AP | Fusion − TGN |
| ---: | ---: | ---: | ---: | ---: |
| 42 | 0.190538 | 0.020783 | 0.192838 | +0.002299 |
| 43 | 0.199188 | 0.020783 | 0.201215 | +0.002027 |
| 44 | 0.283946 | 0.020783 | 0.284480 | +0.000534 |
| 45 | 0.206297 | 0.020783 | 0.209053 | +0.002756 |
| 46 | 0.191709 | 0.020783 | 0.200396 | +0.008687 |
| Mean | 0.214336 | 0.020783 | 0.217596 | +0.003261 |

Rarity counts each directed host pair among the 3,000 selected training events
strictly earlier than the event being scored. Both score vectors are converted to
average ranks (equal scores share a rank) across the same 3,064 ordered validation
events, including 52 published positives. Their normalized ranks are then averaged
with fixed equal weights. Validation labels are used only to compute AP. No arm was
tuned, retrained, or rerun; checkpoint and prediction bytes were verified and the
archived scores were not modified. Rebuilding from saved inputs took 3.51 seconds
on the Windows laptop CPU, including process startup.

The improvement is small and descriptive. Five fits on the same retrospective
case-control validation slice are not five independent tests. The normalization uses
the complete validation score vectors and is **offline**, even though the rarity
counts are strictly past-only and train-only. No test-partition data was read, no
operating threshold was selected, and no online or deployment improvement is claimed.
Unlabelled events are not independently verified benign.

See the [pre-specified plan](PLAN-2026-11-24.md), [full-precision rows](per_seed.csv),
[summary](summary.json), and [content hashes](provenance.json). From the repository
root, repeat with existing inputs and a fresh output directory:

```powershell
.\.venv\Scripts\python.exe -m scripts.run_mentor_fusion --output .build/mentor-fusion-reproduction
.\.venv\Scripts\python.exe -m pytest scripts/test_mentor_fusion.py -q
```

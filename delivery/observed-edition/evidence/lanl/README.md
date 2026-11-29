# LANL tagged-terminal coverage audit

`summary.json` reports how many of the same 50 publisher-tagged sign-ins can terminate at least one eligible two-event route. `terminals.csv` gives the per-tag counts. `intervals.csv` records the seven inspected time intervals, their raw and sampled volumes, and the largest gap between consecutive observed LogOn seconds. All times are elapsed seconds on the LANL dataset clock.

For each tag, the search starts at the beginning of its original eight-hour shift. A successful remote LogOn from A to B can precede a successful remote LogOn from B to C when all three hosts differ and the first event has a strictly earlier timestamp. The original 24-hour maximum gap cannot bind within an eight-hour shift. Each `raw_noncycle` value counts distinct qualifying prior LogOn records, including those that share the same second with each other. `covered` also requires an eligible terminal. `latest_predecessor_event_id` identifies one eligible witness to structural availability. At a tied latest prior second it uses the last source ordinal. Multiple tags can share the same qualifying earlier event.

Raw input comes from the 58-day LANL enterprise collection, via the Imperial College mirror. The script checks both original gzip hashes, all eight normalized fields and zero-based LogOn ordinals of sampled records inside the examined intervals, the published four-field tag tuple, and the earlier sampled coverage count for each tag. It includes every original LogOn from each selected shift start through the last tagged second in that shift, inclusive. Periods between selected shifts and periods after each last tag are outside the audit. The archive documents individual red-team sign-ins. It supplies no reference pair linking the particular earlier event to a tagged terminal. [LANL release](https://doi.org/10.17021/1179829) · [Institutional mirror](https://lanl.ma.ic.ac.uk/data/cyber1/)

Run from the repository root with the original `auth.txt.gz` and `redteam.txt.gz` together in the source directory. The cache stores only the selected shift prefixes as Parquet fragments. The executable reads the gzip stream from the beginning to preserve the prior study's LogOn ordinals.

```powershell
python scripts/observed_lanl_coverage.py --raw-dir 'C:/path/to/lanl/raw'
```

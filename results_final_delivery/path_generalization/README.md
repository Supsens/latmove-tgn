# What the family holdouts say about path detection

This passive audit asks whether previously flagged authentication events form parts of a labeled internal path. It uses fixed results at 50,000 validation alerts per million. It does not generate traffic, retrain models, tune thresholds, reproduce attacks, or infer initial perimeter compromise.

From the project root, choose a fresh output folder:

```powershell
.\.venv\Scripts\python.exe -B -m results_final_delivery.path_generalization.audit --out .build\path-audit-review-01
.\.venv\Scripts\python.exe -B -m pytest -q results_final_delivery/path_generalization/test_audit.py
```

The canonical output is in `../path_generalization_v1/`. Read `family_comparison.csv` for each fixture/family/model, `paired_family.csv` for TGN minus GRU on the same groups, and `seed_cells.csv` for per-seed counts and evidence grades. Files contain no individual-event or incident sequences. Checksums are in `receipt.json`.

| Measure | Numerator | Denominator |
|---|---|---|
| Event true positives | Annotated events that raised an alert, including isolated alerts | Use alert count for precision or annotated event-edge count for recall |
| Path touched | Annotated paths sharing at least one event ID with any predicted path | All true paths |
| True edge coverage | Unique annotated event IDs in the union of predicted paths | All unique true event IDs (not unique host pairs) |
| Exact recovery | True paths whose entire ordered ID sequence equals one prediction | All true paths |
| First recorded event | True paths whose first annotated event appears anywhere in a saved predicted path | True paths in the directly auditable three-seed subset |
| Correct two-event prefix | The first two true IDs begin a single prediction, in order | Directly auditable paths with at least two events |

Each of the four held-out families has 30 distinct truth paths per fixture. The five-seed denominator of 150 is **path replays**, not 150 independent attacks. For seeds 42–44, the auditor independently compares saved path IDs to the fixture's ordered labels and checks the result against indexed rates. Seeds 45–46 have only a pinned index: event-edge, touch and exact counts follow from that index and the checked denominators; first-event and prefix fields are deliberately blank. Other similarly named archives are not substitutes.

Across all families, TGN touched 20/600 path replays on v1 and 18/600 on v2; GRU touched 29/600 and 26/600. Only TGN on v2 has nonzero indexed exact recovery (2/600), and neither success falls in the directly reconstructable subset. These are comparisons on two in-project simulations, not evidence of real-world discovery of previously unseen attacks.

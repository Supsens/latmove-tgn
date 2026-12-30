# Online experiment evidence

All provider jobs here use the existing private Kaggle account. The external publisher's data are a **simulation**; LANL is a separate retrospective annotated authentication sample. Do not pool their APs, or interpret a validation alert cap as a guaranteed test workload. No unmeasured Kev full-test AP is supplied by the classical/graph or logistic tables.

- `raw/prep`, `raw/classical`, `raw/graph`: Kaggle version-1 outputs. `external_classical_graph_v1` is the audited eight-row public 90,000-event test scorecard (including the fixed 50:50 XGBoost/base-TGN validation-percentile ensemble).
- `raw/ablation`: the completed private v1 no-time, no-memory and no-edge-feature base TGN stage. `external_classical_graph_ablation_v1` is the expanded eleven-row immutable snapshot. Add `ablation` after `graph` in the audit command to regenerate it.
- `raw/logistic_lanl` (v1) and `raw/matched_lanl` (v2): whole prepared 250,050-row LANL test, not the full archive. `lanl_logistic_scorecard` checks both control downloads against the canonical input archive. One arm used all 33 features, while the matched arm uses the same 11 inputs and 256 balanced training rows as the frozen tuned Kev head.
- `external_cpu_panel/PROTOCOL.md`: supplement declared after the full classical/graph aggregate results but before panel outcomes. Uniform 512/90,000 public test IDs, no test tuning. `external_cpu_panel/readback` is the provider's source/metadata copy, not a prediction. The notebook is private and the GPU and TPU flags are false. Version 1 source cells were matched exactly to the submitted notebook.
- LANL retrospective case-control panel evidence predates these downloads and is separate; see the offline audit in the delivery. Full-release 58-day census was prepared, not submitted, and is not a matched benchmark.

From the repository root, regenerate into **new** directories (the audits refuse to replace their output):

```powershell
.venv/Scripts/python.exe results_final_delivery/cloud/audit_external.py --stages classical graph --out results_final_delivery/cloud/recheck_external
.venv/Scripts/python.exe results_final_delivery/cloud/audit_lanl.py --out results_final_delivery/cloud/recheck_lanl
```

The external audit checks the pinned normalized input, its three split files, strict temporal separation, uniqueness/nonoverlap, expected row and positive counts, arm and stage manifests, SHA-256s, ordered IDs/time/labels for every prediction, finite scores, AP, cutoff semantics and achieved validation alerts/held-out confusion against the original manifests where available. The frozen-transfer logistic uses a separate manifest and must reproduce its original pilot scores within 1e-10. See each table's receipt for exact source hashes.

### 2026-11-25 recovered artifacts

- `external_classical_graph_ablation_attention_v1/`: 18 scored models or predeclared fusions on the full 90,000-row public simulation test, including all seven attention-stage arms. The attention job produced a complete stage receipt and row-matched validation/test files. No Kev score on all 90,000 is implied.
- `external_cpu_panel/accepted_v2/`: 20 models or fusions on exactly the identified 512 synthetic test events; includes both Kev heads. Not a threshold, the LANL panel, or a full-stream AP.
- `gpu_torchao_repair/STATUS.md`: private GPU error evidence, env-only repaired versions and scientific gates. A provider's job completion alone is not evidence of full Kev coverage.

PowerShell replay from the root, using new output directories. The UTF-8 flag only affects console output on Windows.

```powershell
$env:PYTHONIOENCODING = 'utf-8'
.venv/Scripts/python.exe results_final_delivery/cloud/audit_external.py --stages classical graph ablation attention --out results_final_delivery/cloud/recheck_external_all
.venv/Scripts/python.exe results_final_delivery/cloud/external_cpu_panel/score_panel.py --full-scorecard results_final_delivery/cloud/recheck_external_all --kev results_final_delivery/cloud/raw/cpu_panel_v2/kev_panel --out results_final_delivery/cloud/recheck_sample
```

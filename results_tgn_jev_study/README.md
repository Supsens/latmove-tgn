# Phase 2 TGNN experiments

The [analyst-edition paper](../paper/phase2/analyst-manuscript/EVIDENCE.md)
adds the [fixed TGN–rarity ablation](mentor_fusion/README.md), the
[matched XGBoost–TGN comparison](xgb_tgn_fixed/summary.json) and the
[trained Kev decision-head pilot](kev_pointer_rtx3050_seed42/README.md).
These use different endpoints; see the [mentor results index](../results_mentor/README.md)
for the separate tables and reproduction entry points.

The [manuscript](../paper/phase2/verified-study/phase2-verified-study.pdf)
ties the new pilot to the existing canonical and hosted flow evidence.

| Evidence | Result |
|---|---|
| [CUDA seed-42 pilot](pilot_seed42_gpu/receipt.json) | Validation AP 0.07685 with reused positive features, 0.19054 with recomputed negative features |
| [CPU seeds 42–46](robustness_cpu/summary.json) | Mean validation AP 0.10520 to 0.21434, with gains in 4 of 5 seeds |
| [Typed-model baseline](kev_label_proxy/receipt.json) | Logistic control AP 0.96555 on 104 balanced validation examples for published-annotation membership |
| [Colab control replication](kev_label_proxy/colab-control-receipt.json) | Exact agreement with the local logistic control on the same input rows |
| [Windows trained model](../artifacts/windows-trained-prototype/verification.json) | Five scores, all event IDs and the alert exactly matched the hosted replay |
| [Kaggle continuation](../docs/phase2/evidence/kaggle-task1-20261124/receipt.md) | Verified run counts, current jobs and missing results |

The TGNN pilots used 3,000 training events and 3,064 selected validation events,
including 52 published positives. Both treatments share the event IDs,
chronology, sampler, hyperparameters, and feature scaling. In seed 46 the
corrected treatment lost 0.01652 AP. These are repeated fits on one validation
slice. The expanded benchmark and evaluation on independently held-out
telemetry are separate milestones.

The typed-model input contains only numeric authentication features. Its target
records membership in the published label set. The true status of examples
without a published annotation is unknown. The proxy baseline uses a different
sample from the TGNN pilot, so their AP values cannot rank the two models.

## Reproduce the pilot and regenerate the summary

From the project root, with the prepared public LANL splits in
`.build/flow-session/lanl-flow`:

```powershell
foreach ($seed in 42..46) {
    .\.venv\Scripts\python.exe scripts/pilot_tgn_auth_features.py .build/flow-session/lanl-flow "results_tgn_jev_study/reproduction/seed$seed" --device cpu --seed $seed
    if ($LASTEXITCODE -ne 0) { throw "Seed $seed failed" }
}
.\.venv\Scripts\python.exe scripts/audit_tgn_feature_pilot.py results_tgn_jev_study/reproduction --output results_tgn_jev_study/reproduction/summary.json
```

The audit checks exact row identifiers, all declared artifact hashes, and
recomputes AP from the saved scores. Use a fresh `reproduction` directory for
each attempt. Add `--device cuda` when running one GPU pilot in a fresh folder.
The [original protocol](../docs/phase2/tgn-jev-protocol-2026-11-24.md) and
[replication specification](../docs/phase2/tgn-pilot-replication-2026-11-24.md)
record how the pilots were planned.

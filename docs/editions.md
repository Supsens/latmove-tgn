# Earlier project editions

[Atlas walkthrough](../START-HERE.md) · [Current checklist](../astra_6.3_plan.md) · [Repository map](repository-map.md)

Use this page to match a paper to its prototype and evidence. Several filenames contain “Final”. Each belongs to the hand-in on that row.

## Papers and demonstrations

| Edition | What it demonstrates | Files |
|---|---|---|
| Tracepoint journal | Prospective authentication study, enterprise replay and service calls | [Paper](../delivery/journal/Tracepoint-Journal-Paper.pdf) · [LaTeX](../delivery/journal/Tracepoint-Journal-LaTeX.zip) · [Study viewer](../delivery/journal/Tracepoint-Paths.html) · [Windows kit](../delivery/journal/Tracepoint-Journal-Windows.zip) |
| Observed paths | Eight-route holdout, receipts and exact pairs of sign-ins | [Guide](../delivery/observed-edition/README.md) · [Paper](../delivery/observed-edition/Tracepoint-Paper.pdf) · [Viewer](../delivery/observed-edition/Tracepoint-Paths.html) · [Kit](../delivery/Tracepoint-Observed-Paths.zip) |
| Authentication continuity | Missed transactions, fresh draws and LANL queues | [Guide](../delivery/continuity-edition/README.md) · [Paper](../delivery/continuity-edition/Tracepoint-Paper.pdf) · [Viewer](../delivery/continuity-edition/Tracepoint-Study.html) · [Kit](../delivery/Tracepoint-Continuity-Edition.zip) |
| Eight-draw review | Review budgets and score audit | [Guide](../delivery/review-edition/README.md) · [Paper](../delivery/review-edition/Tracepoint-Paper.pdf) · [Budget explorer](../delivery/review-edition/Review-Budget-Explorer.html) · [Score audit](../delivery/review-edition/Tracepoint-Score-Audit.zip) · [Kit](../delivery/Tracepoint-Review-Edition.zip) |
| Phase 3 | November submission, path metrics and analyst demonstration | [Hand-in](../delivery/phase3/README.md) · [Methods](phase3/path-method.md) · [Launcher](../Run-Final-Project.cmd) · [Rebuild tables](../Rebuild-Phase3.cmd) |
| Mentor review | Analyst workstation and matched comparisons | [Paper](../paper/final/Tracepoint-Research-Paper.pdf) · [LaTeX](../paper/final/Tracepoint-LaTeX-Source.zip) · [Results](../delivery/results/README.md) · [Windows app](../delivery/Tracepoint-Windows-x64.zip) · [Verification](../delivery/FINAL-VERIFICATION.md) |
| Phase 2 | STAR-TGN, frozen experts, transfer and manuscript revisions | [Analyst paper](../paper/phase2/analyst-manuscript/phase2-analyst-manuscript.pdf) · [Evidence](../paper/phase2/analyst-manuscript/EVIDENCE.md) · [Previous manuscript](../paper/phase2/journal-manuscript/EVIDENCE.md) · [Progress log](phase2/progress.md) |
| Phase I | Report, slides and presentation notes | [Submission](../submission/START_HERE.md) · [Report](../submission/STAR_TGN_Phase_I_Report.pdf) · [Slides](../submission/STAR_TGN_External_Review.pptx) · [Review guide](../study-material/MajorProject_Review_Guide.pdf) · [Original templates](templates/) |
| Earlier LANL slice | Compact model, Kaggle slice and injection demonstration | [Paper](../paper/tgn_lateral_movement_paper.pdf) · [Kaggle results and caveats](../artifacts/lanl-slice/paper_numbers1.md) · [Study guide](two_week_yt_plan.md) |

For a Windows kit, obtain the actual ZIP through Git LFS, extract it to a writable local directory and follow the instructions packaged with that edition. The journal kit uses `OPEN-TRACEPOINT.cmd`. Standalone HTML viewers open directly after download.

## Evidence by topic

- **Mentor packet:** [Review ZIP](../delivery/Research-Review.zip), [checksums](../delivery/SHA256SUMS.txt), [build instructions](rebuild-research-paper.md) and [retained inputs](../results_final_delivery/README.md). The manuscript rebuild uses [Rebuild-Research-Paper.cmd](../Rebuild-Research-Paper.cmd).
- **Authentication comparisons:** [Prepared LANL](../delivery/results/lanl_flow/matched_full.csv), [public simulation](../delivery/results/external_synthetic/full_test.csv), [multiple publishers](../delivery/results/multisite/ranking.csv) and [source coverage](../delivery/results/new_datasets/coverage.csv). Compare rows with the same labels, split and supervision. The [multisite walkthrough](phase2/multisite-defense.md) explains the comparison and [read-only replay](../Start-Multisite-Shadow.cmd).
- **Path recovery:** [Family comparison](../delivery/results/authchain_path/family_comparison.csv) and [per-seed evidence](../delivery/results/authchain_path/seed_cells.csv). Two earlier seed-46 hits lack retained sequences. The [blind multi-host study](research/blind-multihost.md) examines sensor coverage separately.
- **Kev and hybrids:** [LANL panel](../delivery/results/lanl_kev/test_panel.csv), [simulation panel](../delivery/results/external_synthetic/kev_uniform_panel.csv), [queue reranking](../delivery/results/lanl_kev/frozen_queue.csv), [fusion study](../results_tgn_jev_study/README.md) and [logistic stack](../delivery/results/logistic_tgn_fusion/comparison.csv). Full-stream Kev runs stopped at a numerical agreement check. Panel scores describe those selected records only.
- **GUIDE incident triage:** [Organization holdout](../research/guide_org_v1/README.md) and [Kev follow-up](../research/guide_kev_v1/README.md) have dedicated rebuilders: [triage](../Rebuild-GUIDE-Triage.cmd) and [Kev](../Rebuild-GUIDE-Kev.cmd).
- **Operational tools:** [Journal walkthrough](phase2/mentor-workbench.md), [shadow evaluation](phase2/shadow-scoring.md) and [private pilot documentation](phase3-pilot.md). Use sanitized authorized data only.

## Rebuild earlier tables

Use PowerShell at the repository root with the project environment, original inputs and a fresh output name. These commands regenerate reports from archived evidence without retraining the models.

```powershell
.\Rebuild-Final-Results.cmd --out .build/mentor-tables-01
.\Rebuild-Mentor-Results.cmd --out .build/mentor-comparison-01
```

The [original mentor comparison](../results_mentor/README.md), [historical dashboard guide](getting-started.md) and [Astra research plan](../astra_6.3_plan.md) describe different sets of experiments. Keep their outputs separate.

## Study materials

[Study roadmap](../STUDY-ROADMAP.md) · [Week 1](../study-material/Tracepoint-Week-1.pdf) · [Week 2](../study-material/Tracepoint-Week-2.pdf) · [Literature review script](../study-material/Literature_Review_Presentation_Script.pdf) · [Architecture and results script](../study-material/Presentation_Script_Intro_Architecture_Results.pdf)

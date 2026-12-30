# Analyst-edition manuscript: evidence and rebuild guide

This is a separate edition of the venue-neutral LaTeX manuscript. It does not replace the original 18-page `paper/phase2/journal-manuscript/phase2-journal-manuscript.pdf` (SHA-256 `7cf3675b4caeff64bc462cb65a8316733d29b4d2d0f0dc3ae136ccd4ee76b5a4`), `paper/phase2/main.pdf`, or the shorter `paper/phase2/verified-study/phase2-verified-study.pdf`.

## Build the editable source

In this directory with a standard TeX distribution:

```text
pdflatex -interaction=nonstopmode -halt-on-error -jobname=phase2-analyst-manuscript main.tex
bibtex phase2-analyst-manuscript
pdflatex -interaction=nonstopmode -halt-on-error -jobname=phase2-analyst-manuscript main.tex
pdflatex -interaction=nonstopmode -halt-on-error -jobname=phase2-analyst-manuscript main.tex
```

The text is split into `front-and-methods.tex`, `results.tex`, `analyst-results.tex`, `calibrated-fusion.tex`, `systems-and-discussion.tex`, `analyst-workflow.tex`, `appendices.tex`, and `kev-proxy.tex`. The pipeline figure is editable TeX. `references.bib` contains the primary references. Both generated table files are included, so compilation requires neither the project datasets nor network access once TeX packages are installed.

To regenerate the tables from the checked project evidence, from the repository root:

```text
python paper/phase2/analyst-manuscript/generate_tables.py --root . --output paper/phase2/analyst-manuscript/tables-generated.tex
python paper/phase2/analyst-manuscript/generate_analyst_tables.py --root . --output paper/phase2/analyst-manuscript/analyst-tables-generated.tex
```

The generator uses standard-library Python 3.10 or newer. It verifies canonical and portable report hashes, validates completion markers and confusion-matrix denominators, deduplicates run identities, and checks overlapping budget rows before generating tables. It has no GPU, training, inference, notebook, or private-archive dependency. Rebuilding a table from audited metrics is not a fresh model run.

The analyst generator uses the repository environment (Python 3.11 or newer and Polars). It checks paired historical metrics using `scripts/lab_evidence.py`, reads the separate content-bound fusion results, and independently applies the recorded inclusive threshold to the designated score archive, matching the alert identity set and published-label counts. With full pilot inputs available, reproduce the fusion under a fresh output directory with `python -m scripts.run_mentor_fusion --output .build/mentor-fusion-reproduction`. That operation verifies frozen predictions and weights without loading or training a model. Local notes are deliberately excluded from all these calculations.

## Analyst-edition sources of record

| Evidence | Source and SHA-256 (raw file bytes) |
|---|---|
| Historical 8-model summary | `results_final_matrix/lanl/lanl_final_summary.csv` (`6f1d6ccf7d1eef50f115e34538e38df4a5ca0be49444feb3b46c67a27039d5ef`) |
| Paired historical seeds | `results_final_matrix/lanl/lanl_per_seed_all.csv` (`a91337fdb247a7458fcc4012f7de8b3fee6c0327172108f4e81a0b3d4720549e`); historical prepared data identity `f087dcfa1e9a7a61f7378028e04f179186e9d9f574817353578632ace36c2d21` |
| Three-arm offline fusion | `results_tgn_jev_study/mentor_fusion/PLAN-2026-11-24.md`, `per_seed.csv` (`7cd2f6490f72667a9853781cc16c3e2f5d5ab2f63d978368433ae90b7f3ab3f7`), and `provenance.json` (`03b952e8f6b57827096b995634c58f978a45b345ef84d6e57ae9d36050d3d2e0`) binding the plan, source, data, archived weights/predictions and outcomes |
| Separate XGBoost and TGN blend | `results_tgn_jev_study/xgb_tgn_fixed/PLAN-2026-11-24.md`, `comparison.csv` (`d479921e6ac413a87bd72bd812d3e9ffd566487c898a12d62e21de023548ac5a`), and `summary.json` (`d50f2d94f5c6cbfcb8651e6af681b719d14f0c3fa534bad294be9ef653c7e76a`) binding the audited seed-42 snapshot and exact matched validation/test artifacts. To reproduce when the archived inputs are locally available, run `python results_tgn_jev_study/xgb_tgn_fixed/run_fixed_fusion.py --output .build/xgb-tgn-fusion-reproduction`. |
| Separate Kev annotation-membership proxy | `results_tgn_jev_study/kev_pointer_rtx3050_seed42/metrics.json` (`3892d4b4d69fcc6aa13370331922fa5d401d8ec76611a55623d6dba1b46d7d29`) binds `validation_scores.csv` (`f0f276a1acb25a19f09f30eaad04f7f29bcf29c1f2c6bbb090a3fa5cf3862ca0`), the tuned head, the pinned release inputs, and the `kev_label_proxy` train/validation split and raw logistic scores. The manuscript table is recomputed from these scores; no model reload or refit is needed. |
| Designated alert walkthrough | `artifacts/runs/tgn-s42-b1000-64ec36fb7d/manifest.json` (`eddfec75951bbd66c8a92fab245fbf0fe739fb42b86bca461cf5d47fc88f6c66`), `scores.parquet` (`c83711f88e4bd45f9c4c8e90f1ee0c33bc34b49f0a658499e873279c73ab5262`), `alerts.parquet` (`6e15d575fef09893a792c3891018d39583f1bb3c466cdaace506348849f87050`), and `event_metrics.json` (`4708b721a1edb78ed0f136212ac8dba9d0c342591a7684fe7f03194381ef3dae`) |
| Context linked by event identity | `data/processed/lanl/test.parquet` (`195569129a161d4b4e0ff7f331faff139595f0c79a988e202de5ff15f92a3e58`) and `subset_manifest.json` (`77adc780f93e21ff31a44f028f7ccd78496b843abd7608f6baa62d8be63ad62d`). Its v2 fields are not the exact v3 scorer inputs or feature attributions. |

The designated walkthrough uses one recorded run, not a reconstruction of the historical model matrix. The rarity fusion uses a small validation population. The validation-calibrated XGBoost blend uses a different retrospective benchmark. These outputs cannot be pooled or used as evidence of live detection or analyst effectiveness.

## Source of record

| Content | Immutable or archived source |
|---|---|
| Registered split, label and threshold policy | `docs/phase2/research-protocol.md` (SHA-256 `f79a43a88157cc63c3f9c78822031eb6c1f1189636f13d0f1488855b53424107`). The local addendum is `docs/phase2/tgn-jev-protocol-2026-11-24.md` (`f472f7c534a5dc5bf8ec5092ec2f641b26f18d151af3a804150458f425c4af1f`). |
| Canonical means, paired intervals and full 60 per-seed budget rows | `docs/phase2/evidence/session-03/analysis/analysis_manifest.json` (`9cc01c2acefe88eed13630c6999abc2e0605a048b5c15d6af7285aba199a0837`) and manifest-bound `summary.csv`, `per_seed.csv`, `paired.json`, `audit.json`. Canonical run set `bf5df0f669b8b827fa8c5b0c4b78c6d8c21520c30fbcf968fce1565d593b0c1a`; trainer `e8785e30ddafc38545fb8425c4f7d9d81ca1fe0287e22883317494a8829c6f70`; prepared data `5e296cc970ac2b377e69931d2828ee37843d7902980ec594378a96f281e92b8b`. |
| Deduplicated flow coverage, primary results, and 33 seed-42 budget rows | `docs/phase2/evidence/kaggle-task1-20261124/audited-inventory.json` binds all verified primary runs. Seed-42 budget grid: `docs/phase2/evidence/notebook-20261115/flow-report-seed42-complete/report-manifest.json` (`c300246bee516278ada78041fc3d7ec24fcee158131c4afc580aa0930ccea5a0`), `operating-points.csv`. Later aligned seed-43 pair: corresponding files in `flow-report-s43-slice02` (manifest `c2ec94d402c72fd4e4190002417de197acd840dd4e8f0ab373365fe9a6b9746d`). |
| Later complete seed-43 core audit and seed-44 attention single outcome | `docs/phase2/evidence/kaggle-task1-20261124/core-s43-slice03/evidence/result-audit.json` (`67c25f698842bb602ec8ccaab14f840e41a6910df3d176c7bc1c755ef8da436b`), snapshot `e3db80183d276620b0d84e1957465dcae5ddd9e15fee36efab67bdfdced06964`; `docs/phase2/evidence/notebook-20261115/core-s44-slice01/evidence/result-audit.json` (`8d323ef5f0a9ccfbfa80d73b4fe8612f36854d4ce5dce0626f9cba8203b8e607`). Prepared portable archive `7ff3e790787144889eb1e8e291fed4ee525e24c04dfc4be9f0fdc7fb84300f08`. |
| Export parity, real development telemetry and historical paced load | `docs/phase2/evidence/session-01/trained-bundle/export-receipt.json`; `docs/phase2/evidence/session-01/lab-session01/receipt.json` (`35e71481d6b4bd22c21148fcb9baa07dbaf9643139d62f6a1ad1407ef1e6eab2`); `docs/phase2/evidence/session-01/load-session01/receipt.json` (`289675a03e2de08226f9c7aa832ef6d98e285bcdca789ea86e2e0c38f1fa45d9`). |
| Separate notebook load and Windows check | `docs/phase2/evidence/notebook-20261115/stream-30min/receipt.json` (`12cb1eabd3cfba73ea0f6684d3e9490737631363b0355d1927dbd63df0848703`); `artifacts/windows-trained-prototype/verification.json` (`80472915aa1a09e6ed3bbeb9424db6621603bd9e109b4231eb685f0fd169da8b`). Shared bundle `60fe71c2e3c3e1410f52fe4ebe9acdd396f17b707fc1752a43f42ff88a5f6a82`. Human-readable procedure: `docs/phase2/local-trained-prototype.md`. |
| Windows sixteen-computer synthetic routine replay | `docs/phase2/computer-lab-verification.md` (`a7ec3b9fee3bd250d929240598d4c432cf7d7cddd8c256d20921ad5b54faad7b`). Post-warm-up latency is event-weighted timestamp-group scoring time, not browser rendering; the source documents the browser control verification separately. |
| Local one-epoch TGNN GPU pilot and CPU replication | `results_tgn_jev_study/pilot_seed42_gpu/receipt.json` (`c2330dee05da7f0c3ed1c7c68154bcb7f1104b0bb571f2fbf0f360c198e7e791`) and `results_tgn_jev_study/robustness_cpu/summary.json` (`0e95c866a26615eea27dde2e21eb56e4ab463aecf6bedf3a60702d9242092be9`). Each seed receipt binds its saved ordered input IDs and predictions. The original GPU runner is `.build/pilot_seed42_gpu-registered-source.py` (`0e5d779d918b5b8d8da4ef8e1304b22c3058d2357032b40d1d00cb2715107e51`). |

Preparation and report inventories: `docs/phase2/online-only-handoff.md`. Engineering replay and service contract: `docs/phase2/live-integration.md`. The portable Kaggle CPU continuation and the Windows local validation/fixture exercise are different execution tracks. Verification of an archived report's bytes does not replicate its scientific result, and numerical replay does not assess efficacy. No independent five-session hold-out and no paired five-seed flow estimate are claimed.

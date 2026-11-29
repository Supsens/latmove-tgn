# Private Kaggle retrieval manifest

These are account-scoped records; **do not change visibility**. The public simulation is a public source; models, private kernels and local evidence are not public releases. Asynchronous provider status is distinct from audited output. Local audit proofs bind file contents even when a provider's default "latest" version later changes.

| Study | Project-owned Kaggle notebook (owner: supsen) | Immutable version | Raw folder |
|---|---|---:|---|
| Shared synthetic-auth preparation | latmove-synthetic-auth-prep-20261124 | 1 | raw/prep |
| External classical + frozen matched logistic | latmove-synthetic-auth-classical-20261124 | 1 | raw/classical |
| External graph | latmove-synthetic-auth-graph-20261124 | 1 | raw/graph |
| External TGN ablations | latmove-synthetic-auth-ablation-20261124 | 1 | raw/ablation |
| External GRU, attention & hybrid | latmove-synthetic-auth-attention-20261124 | 1 | raw/attention; all seven arms accepted, see external_classical_graph_ablation_attention_v1 |
| Full prepared LANL, 33-feature logistic | latmove-logistic-lanl-s42-20261124 | 1 | raw/logistic_lanl |
| Full prepared LANL, matched 11-feature logistic | latmove-kev-matched-logistic-20261124 | 2 | raw/matched_lanl |
| Full prepared LANL, frozen Kev heads | latmove-kev-lanl-frozen-replay-20261124 | 2, 3 | v2 dependency ERROR; raw/kev_lanl_v3: numerical gate STOP, zero held-out rows. See gpu_torchao_repair/failure_receipt.json |
| Full public simulation, frozen Kev heads | latmove-kev-synthetic-auth-transfer-20261124 | 1, 2 | v1 dependency ERROR; raw/kev_external_v2: numerical gate STOP, zero held-out rows. See gpu_torchao_repair/failure_receipt.json |
| Supplemental public 512-row CPU Kev experiment | latmove-kev-synthetic-cpu-panel-20261124 | 1, 2 | raw/cpu_panel_v2; complete and audited: external_cpu_panel/accepted_v2 |

On the authorized account, obtain a provider status with `uv tool run --with six --from kaggle==2.2.5 kaggle kernels status supsen/<slug>`. Read an exact version using `uv tool run --with six --from kaggle==2.2.5 kaggle kernels output supsen/<slug>/<version> --page-size 200 -q -p <NEW_DIRECTORY>`. These are read-only Kaggle operations. Never post credentials, use logs as substitute predictions, or download into an accepted folder with force enabled.

# Seed 44 slice 02: hosted completion metadata only

The authenticated Kaggle CLI reports `KernelWorkerStatus.COMPLETE` for exact
version `supsen/latmove-flow-core-s44-slice02-20261124/1` on 24 November 2026.
The hosted controller's `session-status.json` says `state: complete`, research
`returncode: 0`, `job: core`, `seeds: [44]`. A duplicate status file was
byte-identical and the retained provider log independently prints the same
controller status and `supervisor_returncode: 0`. The exact `latest.json`
matches the duplicate hosted `last-snapshot.json`. It advertises a final
391-member snapshot `snapshot-1795532888418165106-44ae61561fc7.bin`, SHA-256
`44ae61561fc7be29f0b6d559a1163d382d2a89c288f6c57a74d7572145cefd1a`.

The requested core stage is expected to include `tgn_attn-s44`, `gru-s44`,
`tgn_gru_mean-s44`, `star_tgn_hybrid-s44`, `star_tgn_hybrid_no_risk-s44`,
`star_tgn_hybrid_no_path-s44`, and `star_tgn_hybrid_no_sequence-s44`. The
reviewed controller rejects a successful core stage when any expected run
is pending. However, the provider output did not expose the per-run
`result-audit.json` as a standalone small file. No archive, model weights,
prediction data, or run marker was downloaded or independently verified.
Only one previously transferred seed-44 run remains counted in the 19-run
verified inventory; this directory is not a new numerical result release.

| Downloaded metadata | Local SHA-256 |
|---|---|
| `session-status.json` | `82f01cea54bfa80ab1c4a81e5ea9c2991c30b0ec339f510b78f9db0f26f15bee` |
| `latest.json` | `ef085796858264ca31256f358e69376d0b040fbe36855295a670cca946fce058` |
| `resume-request.json` | `99be8da4119bb58271a37f104b31fff3316276698a3ff3dbab1bbcaafd52674b` |
| `latmove-flow-core-s44-slice02-20261124.log` | `97cce7256ee328d95571289b782536d67e0a779e93d982d4ca36a5b3045c9b3f` |

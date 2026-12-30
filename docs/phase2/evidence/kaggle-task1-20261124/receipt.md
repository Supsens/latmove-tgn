# Kaggle flow continuation receipt — 24 November 2026

Verified inventory: **19/55 focused runs, 15/35 core runs**. This is an
inventory of previously hosted audits plus the newly verified seed-43 audit,
not a new pooled statistical report. [Machine-readable inventory](audited-inventory.json)
lists all 55 registered IDs, audit-source hashes, and verified marker hashes.

| Seed | Verified core | Verified controls | Provider state |
|---|---:|---:|---|
| 42 | 7/7 | 4/4 | Previously complete |
| 43 | 7/7 | 0/4 | `supsen/latmove-flow-core-s43-slice03-20261124/1` COMPLETE; research return 0 |
| 44 | 1/7 | 0/4 | `supsen/latmove-flow-core-s44-slice02-20261124/1` RUNNING; only slice 01's result is counted |
| 45 | 0/7 | 0/4 | Reserved for Colab; no Kaggle submission |
| 46 | 0/7 | 0/4 | `supsen/latmove-flow-core-s46-20261124/1` RUNNING; new private CPU submission |

### New verified results

Seed 43's [hosted stage audit](core-s43-slice03/evidence/result-audit.json) verified
all seven expected core IDs. The five previously audited overlaps had identical
completion-marker hashes and metric rows. The [transfer receipt](core-s43-slice03/transfer-receipt.json)
verifies all **359** declared members of the **297,412,542-byte** opaque archive
`snapshot-1795530010526022552-e3db80183d27.bin`, SHA-256
`e3db80183d276620b0d84e1957465dcae5ddd9e15fee36efab67bdfdced06964`.

The snapshot, prior branch, and release matched the approved input v3
(`7ff3e790787144889eb1e8e291fed4ee525e24c04dfc4be9f0fdc7fb84300f08`),
archived trainer (`a9919dfea76cb37b78aff789e18b7f2aeaa351d4a8d7576c9f7d6d939f30d489`),
and prepared dataset (`57abf56c908e13c03de517c7ebc82d44968d901d0880c35ff4402d43ff62b85f`).
All three seed-42 frozen selections matched both their JSON hashes and chosen
configurations. The stage ran in the original CPU environment. Session elapsed
time was **4,869.87 seconds**; the hosted test receipts report 59 Phase 2 and
13 archived-source tests passed. No model was deserialized or executed locally.

| New seed-43 result | AP | Recall | Precision | False alerts | FP/M label-0 |
|---|---:|---:|---:|---:|---:|
| Hybrid without path | 0.000962179527 | 0.06 | 0.000340792912 | 8,800 | 35,200 |
| Hybrid without sequence | 0.000366422457 | 0.00 | 0.00 | 14,616 | 58,464 |

The operating point is validation-selected at 1,000 alerts per million; the
observed test rate may differ. Paired learned-hybrid minus exact-mean AP is
`+0.000471623714` on seed 42 and `-0.001696086615` on seed 43. No five-seed
uncertainty, flow-benefit attribution, or superiority claim is supported.

### Inventory still missing

Attention-TGN has three audited seeds; GRU, exact mean, learned hybrid, and the
three hybrid ablations each have two. Each of the four controls has one.

- Seed 43: `tgn-s43`, `xgboost_supervised-s43`, `rarity-s43`, `isolation_forest-s43`.
- Seed 44: `gru-s44`, `tgn_gru_mean-s44`, `star_tgn_hybrid-s44`,
  `star_tgn_hybrid_no_risk-s44`, `star_tgn_hybrid_no_path-s44`,
  `star_tgn_hybrid_no_sequence-s44`, `tgn-s44`, `xgboost_supervised-s44`,
  `rarity-s44`, `isolation_forest-s44`.
- Seed 45: `tgn_attn-s45`, `gru-s45`, `tgn_gru_mean-s45`, `star_tgn_hybrid-s45`,
  `star_tgn_hybrid_no_risk-s45`, `star_tgn_hybrid_no_path-s45`,
  `star_tgn_hybrid_no_sequence-s45`, `tgn-s45`, `xgboost_supervised-s45`,
  `rarity-s45`, `isolation_forest-s45`.
- Seed 46: `tgn_attn-s46`, `gru-s46`, `tgn_gru_mean-s46`, `star_tgn_hybrid-s46`,
  `star_tgn_hybrid_no_risk-s46`, `star_tgn_hybrid_no_path-s46`,
  `star_tgn_hybrid_no_sequence-s46`, `tgn-s46`, `xgboost_supervised-s46`,
  `rarity-s46`, `isolation_forest-s46`.

Seed 46 uses release 3, the audited seed-42 private branch
`supsen/latmove-flow-branches-20261121/5`, and its three frozen selections.
Kaggle accepted a 180-minute controller envelope with an 11,100-second provider
limit. Seed 44 and seed 46 occupy the two Kaggle slots. Count no rows from
either active job before its exact archive and hosted audit verify. No optional
control was launched ahead of core, and no paid service or accelerator was used.

The seed-43 read-only reporting notebook is staged locally at
`artifacts/portable/flow-kaggle-task1-20261124/core-s43-report-v1`. It checks the
private branch-manifest hash and all three frozen selections before generating
the registered 100/1,000/10,000-per-million operating points. It was not
submitted while both training slots were occupied.

### Private Dataset preservation

The existing private lineage
[`supsen/latmove-flow-core-s43-snapshots-20261124/4`](https://www.kaggle.com/datasets/supsen/latmove-flow-core-s43-snapshots-20261124/versions/4)
was **READY** at 14:44 UTC. The exact versioned remote inventory matched the
package. All five complete files were downloaded again from version 4 and
matched the local package bytes by size and SHA-256, including both full
opaque archives. No old Dataset version was removed.

| Remote file | Bytes | SHA-256 |
|---|---:|---|
| `branch-manifest.json` | 711 | `f29bd0caa0575cd0754a2a150c69e025ae018e0802a84c7a70fad0ecbfe29123` |
| `core-s43-e3db80183d27-latest.json` | 968 | `a312136c4c296c878ca70f4f96bff6aca4c6867cdf8728d4292f5461c2e91020` |
| `static-s43-v4-6b31d56c6855-latest.json` | 968 | `73f47d53deaf12499f0fe1d652e49030a0bfec9f1ead2735bf449b0277076a36` |
| `snapshot-1795530010526022552-e3db80183d27.bin` | 297,412,542 | `e3db80183d276620b0d84e1957465dcae5ddd9e15fee36efab67bdfdced06964` |
| `snapshot-1795061778034218837-6b31d56c6855.bin` | 85,542,415 | `6b31d56c6855d9020e4999a3ea7483b4272f82f9246518ae412db98f786f73a5` |

# Journal manuscript: evidence and rebuild guide

This is the expanded venue-neutral LaTeX manuscript. It is not a replacement for `paper/phase2/main.pdf` or the shorter `paper/phase2/verified-study/phase2-verified-study.pdf`. Those PDFs retain SHA-256 values `6e1724e3528401c0e519ea6c73e9b696fcd6f9cb54c2d87336e78ec8e2b7c9e6` and `d409247197d6455fe18b0aab10eb23602924b972934c7636b31422ad797694ba`, respectively.

## Build the editable source

In this directory with a standard TeX distribution:

```text
pdflatex -interaction=nonstopmode -halt-on-error -jobname=phase2-journal-manuscript main.tex
bibtex phase2-journal-manuscript
pdflatex -interaction=nonstopmode -halt-on-error -jobname=phase2-journal-manuscript main.tex
pdflatex -interaction=nonstopmode -halt-on-error -jobname=phase2-journal-manuscript main.tex
```

The text is split into `front-and-methods.tex`, `results.tex`, `systems-and-discussion.tex`, and `appendices.tex`. The pipeline figure is editable TeX. `references.bib` contains the primary references. `tables-generated.tex` is included, so compilation requires neither the project datasets nor network access once TeX packages are installed.

To regenerate the tables from the checked project evidence, from the repository root:

```text
python paper/phase2/journal-manuscript/generate_tables.py --root . --output paper/phase2/journal-manuscript/tables-generated.tex
```

The generator uses standard-library Python 3.10 or newer. It verifies canonical and portable report hashes, validates completion markers and confusion-matrix denominators, deduplicates run identities, and checks overlapping budget rows before generating tables. It has no GPU, training, inference, notebook, or private-archive dependency. Rebuilding a table from audited metrics is not a fresh model run.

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

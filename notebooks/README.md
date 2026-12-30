# Hosted notebook entry points

These two `.ipynb` files are **templates**. The packager inserts the verified
input checksum into upload-ready copies:

- `artifacts/portable/flow-20261115-v3/kaggle/kaggle_flow_resume.ipynb`
- `artifacts/portable/flow-20261115-v3/colab/colab_flow_resume.ipynb`

Use the [online-only handoff](../docs/phase2/online-only-handoff.md) for commands,
private Dataset attachment, Drive paths and verification receipts. The opaque
`portable-flow-inputs.bin` is a ZIP archive; keep its filename to prevent Kaggle
from automatically unpacking it before hash verification.

Default: CPU, managed Python 3.12.3, verification only, 90-minute bound including
15 minutes for export. Kaggle verification and fresh-session recovery passed;
Colab/Drive verification is pending. `scripts/prepare_portable_notebook.py`
prepares separate bounded `verify`, `core` and `controls` tasks from the saved release.

For the current branch merge and continuation, attach both the private input
release and `supsen/latmove-flow-branches-20261121/3`. The generator accepts
`--branch-dataset owner/slug/version --branch-package /path/to/package` and embeds
the exact branch-manifest checksum and snapshot hashes. This avoids the observed
missing `kernel_sources` mounts. The package uses flat files and opaque `.bin`
archives so ordinary private Dataset creation preserves both snapshots intact.

Current submitted tasks are `artifacts/portable/flow-merge-controls-slice01-v1/`,
`artifacts/portable/flow-controls-s42-slice02-v1/` and
`artifacts/portable/flow-core-s43-v2/`. The two training notebooks own isolated
runtime copies and caches; chronological streams are not split between notebooks.
The completed core slice 03 audited all seven seed-42 core methods. Check existing
statuses before submitting another version.

For core seeds 43–46, pass `--frozen-selections` pointing to the verified seed-42
`selection-audit.json`, currently
`docs/phase2/evidence/notebook-20261115/flow-report-core7-s42/selection-audit.json`.
The generated notebook verifies all three selection-file hashes and chosen
configurations in the primary snapshot before controller execution. The input
release remains `artifacts/portable/flow-20261115-v3/`. Thirty-eight focused
generator/integrity tests passed on Kaggle; receipts and current status are
linked from the handoff.

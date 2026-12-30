# Phase 2 manuscript workspace

Active work follows [the Kaggle/Colab-only plan](../../phase2_online_only_plan_2026-11-15.md).
Existing AWS build/analysis receipts below describe historical evidence; new
analysis and PDF compilation run in hosted notebooks.

Working title: **Temporal Graph Models for Lateral-Movement Detection:
Ablations, Operational Trade-offs, and a Streaming Prototype**.

Historical release: **verified 3-page staged draft**, updated 13 November 2026. Included the
registered protocol, audited canonical five-seed LANL results/paired uncertainty
and measured streaming engineering evidence. Session 03 generated
`canonical-results.tex` after artifact, source, selection and checkpoint checks,
then compiled/rendered the paper on AWS. `paper-receipt.json` contains delivery
hashes; complete build logs and previews are in
`docs/phase2/evidence/session-03/paper-complete/`.
The existing `paper/star_tgn_hybrid_v3/` draft is historical evidence. Independent
held-out session efficacy, historical reference provenance and the final
introduction/discussion remain pending. Venue selection is still outstanding.

Planned sections:

1. Introduction: controlled mechanism study and operational transfer questions.
2. Related work: temporal graph memory, sequence controls, authentication anomaly
   detection, strict-past evaluation and streaming security analytics.
3. Methods: score-before-observe; TGN memory/time/edge ablations; exact-expert
   averaging and supervised controls; source-bound experiment/cache identities.
4. Registered protocol: reference `docs/phase2/research-protocol.md`; enriched
   LANL limitations, retrospective exposure, chronological partitions, seeds,
   selection and alert-budget rules, paired uncertainty.
5. Streaming system: authenticated all-event ingestion, immutable bundle,
   causal timestamp groups, journal/snapshot/outbox recovery, unknown fields,
   warm-up, integration coverage and domain shift.
6. Results: generated exclusively from verified canonical run/prediction hashes;
   separate offline results, independent sessions and engineering measurements.
7. Limitations: provenance gaps, prevalence, incomplete negatives, lab scale,
   sample dependence, local single-owner capacity and conditional integration.
8. Reproducibility appendix: source/data/configuration/bundle hashes, compute/cost,
   environment lockfiles, omitted-run dispositions and reproduction commands.

Reproduce the results artifact in a hosted Kaggle or Colab runtime:

```bash
python -m cloud.phase2.regenerate_canonical /path/to/RUNSET \
  --training-source /path/to/archived-session02-source --output /new/analysis
cp /new/analysis/canonical-results.tex paper/phase2/
```

Then build on that cloud runtime from this directory:

```bash
xelatex -interaction=nonstopmode -halt-on-error main.tex
bibtex main
xelatex -interaction=nonstopmode -halt-on-error main.tex
xelatex -interaction=nonstopmode -halt-on-error main.tex
```

TeX Live requires XeLaTeX, IEEEtran, the included LaTeX packages and fonts;
minimal Ubuntu builds need `texlive-fonts-recommended` as well as
`texlive-xetex`, `texlive-publishers` and `fonts-texgyre`.
Times New Roman/Arial/Consolas are used when installed, otherwise TeX Gyre
Termes/Heros/Cursor. The compiled PDF and editable results artifact are mirrored
from the successful cloud session. See `docs/phase2/session-03.md` for receipts.
## Current notebook-built release — 24 November 2026

`main.pdf` is the verified **five-page staged manuscript** from Kaggle
`supsen/latmove-paper-20261124/1`, created at **09:21:24 UTC**. It includes all
**eleven audited seed-42 methods** and **33
operating-point rows**, including the completed base-TGN control. The generated
table is bound to `docs/phase2/evidence/notebook-20261115/flow-report-seed42-complete/`.
Hosted packaging checks passed five integrity tests, syntax and fatal lint;
receipts are in `docs/phase2/evidence/notebook-20261115/paper-checks/`.

All **40 declared build artifacts** passed transfer hashes. Three XeLaTeX passes
plus BibTeX, source/evidence checks, PDF text gates and online rendering passed.
All five original online-rendered page images were visually inspected; there is
no clipping, overlap, unreadable table data or missing glyphs. Font fallback and
the sparse final page are accepted for this staged draft. Build, transfer and
visual receipts are in `docs/phase2/evidence/notebook-20261115/paper-seed42-complete/`.

| Current artifact | SHA-256 |
|---|---|
| Published `main.pdf` (5 pages, 71,104 bytes) | `6e1724e3528401c0e519ea6c73e9b696fcd6f9cb54c2d87336e78ec8e2b7c9e6` |
| Hosted source archive | `8de702c9ebcc83151a11eae62c6d87e6efe816971108bd90d9610ae0e6f9c25c` |
| Hosted paper receipt | `c14d0d88a3a8543c2d2f5080c8ba64ff142e27a7bf4b9012f299de328d1b304f` |
| Generated `flow-comparison.tex` | `4821fa328017d7dcb7a513f3f3db152fa5fa672f7e3c05af7f19c1793fabc0ff` |

The preceding release and publication receipt are preserved in
`releases/previous-90a3e9fccfa6/`. The new PDF retains one-seed flow interpretation,
validation-only thresholds and pending five-seed uncertainty, matched auth-only
flow benefit and independently collected held-out efficacy.

## Preceding notebook-built release — 21 November 2026

`releases/previous-90a3e9fccfa6/main.pdf` is the **five-page staged manuscript** compiled and rendered on Kaggle
notebook **`supsen/latmove-paper-20261121/2`** from task
`artifacts/portable/paper-notebook-v4`. The hosted PDF creation time is
21 November 2026, 06:30:32 UTC. The version-pinned Kaggle status is complete.
It includes portable recovery, the verified 30-minute generated-load measurements,
and **ten audited seed-42 flow rows: all seven core methods plus three static
controls**. Coverage at this paper's capture is **10/55 focused runs and 7/35
core runs**. The no-risk, no-path, and no-sequence hybrid ablations are included;
the seed-42 base-TGN flow control and later seeds remain pending at capture.

The generated `flow-comparison.tex` is copied byte-for-byte from the hosted
prediction audit. The verified report and its **30 method/budget rows** are in
`docs/phase2/evidence/notebook-20261115/flow-report-core7-s42/`.
The hybrid-versus-mean and ablation comparisons are descriptive single-seed
evidence. Five-seed paired flow uncertainty, matched authentication-only flow
benefit, independent held-out detection efficacy, and historical reference
provenance remain pending. The separate historical canonical five-seed results
retain their original attribution.

Build receipts and all five hosted page previews are preserved in the new
evidence directory:
`docs/phase2/evidence/notebook-20261115/paper-core7-s42/`.
The aborted download was completed by retrieving the missing
`paper-output/text-extraction.log` from version `/2`; the hosted receipt was also
downloaded again from that exact version and matched the collected evidence.
`scripts/collect_portable_receipt.py --kind paper` verified **all 41 declared
build artifacts**. Its suffix policy retains 38 files including the hosted
receipt; the four verified intermediate files `main.aux`, `main.bbl`, `main.blg`,
and `main.out` remain in the complete download at
`artifacts/portable/paper-output-v4/paper-output/`.

Three XeLaTeX passes plus BibTeX, hosted PDF text gates, and online rendering
passed. All five original `page-N.png` images were opened and visually inspected.
`visual-review.json` records a **pass for staged release**, separately from the
unchanged hosted and transfer manifests. No clipping, overlap, unreadable table
cells, or missing glyphs were observed. Final-pass logs have no unresolved
references/citations or overfull boxes. Font fallback and underfull-line warnings
remain, and the final page is sparse; these are accepted for this staged draft,
with final submission layout still outstanding. No new compilation or rendering
was performed during publication.

Exact release and evidence identities (SHA-256):

| Artifact | SHA-256 |
|---|---|
| Published `main.pdf` (5 pages, 70,380 bytes) | `90a3e9fccfa621bf6bf264339d5287948dd82c2ea023a186bac7c08c640d85aa` |
| Publication `paper-receipt.json` | `98509beff44fe5ffe1951fcf8f936347832a2884f946e00eface341ea93b80c3` |
| Evidence `paper-receipt.json` | `66f7d715e4e07730ee821ac1c1794e5f52dd15a9247eb2543facd6a67fd0a495` |
| Evidence `transfer-receipt.json` | `37ad59d713f760f4ec88221b1c194ab63e9e191fbfa6e7033aae071cbc2d4273` |
| Evidence `visual-review.json` | `978b3d85c64693e841e140230ae0dfaeaad1732fcd33bed8b323ab28e72286ec` |
| Hosted input archive | `c677641b0d1541973b28c6c72ff7235376e87f08bd60b1083a5fe762fd3df07a` |
| Original flow `report-manifest.json` | `994ebb655be39895049a05f7328f7a5d6277aaf70a674c9d7999b8c704325c77` |
| Generated `flow-comparison.tex` | `46d28a96ea3006dcfb424a7dd8910acd80a1f60a1bd271d612a7d7ca378ecebe` |

`scripts/publish_notebook_paper.py` published the verified PDF and generated
flow table. The four other manuscript source files matched the hosted hashes.
The preceding five-page release and its publication receipt are preserved at
`releases/previous-b7377ccf2bdd/`; its PDF SHA-256 is
`b7377ccf2bdd30c20413ee7ce4962a26fa634523f8014f8a2379dd38013b6eb7`.
The earlier four-page PDF remains at
`releases/previous-808da06c9126/main.pdf`, and the three-page release remains at
`releases/previous-008b4bdf5520/main.pdf`.

Commands and ongoing research status are in
[`docs/phase2/online-only-handoff.md`](../../docs/phase2/online-only-handoff.md).

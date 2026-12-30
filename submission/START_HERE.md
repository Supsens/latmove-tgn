# STAR-TGN delivery — 6 November 2026

The Phase-I submission files are ready:

- `STAR_TGN_Phase_I_Report.docx` — 33-page editable report, with PDF companion.
- `STAR_TGN_External_Review.pptx` — 11 editable slides with speaker notes.
- `../paper/star_tgn_hybrid_v3/main.pdf` — eight-page IEEE-style **partial-results paper draft**; editable `main.tex` and `references.bib` are alongside it.
- `../paper/star_tgn_hybrid_v3/supplement.pdf` — experimental protocol, reproduction and execution details, with editable source.

The original templates and earlier manuscript/results are preserved. Unconfirmed signatures, designations, certification and individual contribution declarations remain unfilled.

The implemented software includes the frozen graph-plus-GRU hybrid, selective risk, causal completed-flow features, shared-checkpoint mean control, ablations, cloud runners, metric regeneration and evidence dashboard. Run `start_hybrid.ps1` from the project root, then open `http://127.0.0.1:3013/hybrid`. It reads verified saved predictions; it does not start local training.

AWS is continuing independently overnight. The current worker terminates **no later than 07:38 IST on 7 November**; its normal queue deadline may shut it down around 07:25–07:28. Check back around **08:00 IST**. The full experiment matrix is not guaranteed to finish in this session. Read `cloud/star_v3/HANDOFF.md` for status, checkpoint recovery and dashboard refresh commands before resuming.

The first new synthetic background does **not** establish STAR superiority: mean AP is 0.2393 for the hybrid, 0.2365 for plain fusion and 0.2623 for TGN. All four paired hybrid-versus-mean intervals include zero. The manuscript states this and keeps LANL results separate. Final measured tables and the final paper must wait for the unfinished experiments.

Verification completed so far: 22 focused local non-training tests, 21 frontend tests, and 22 cloud tests with one Windows-only check skipped. Desktop/mobile browser replay checks passed. No laptop training or experiment preprocessing was used.

`STAR_TGN_Implementation_Package.zip` contains an allowlisted source and document snapshot with a SHA-256 inventory. Its adjacent `.manifest.json` records the final archive hash and verification result. It excludes credentials, virtual environments, node_modules, large raw datasets/checkpoints and historical result folders. Download cloud evidence separately when reproducing. The pinned official TGN source and its Apache 2.0 license are included; no new license for the project's own code is asserted.

# Detection experiment results

The CSVs in this folder are separate comparisons, **not one leaderboard**. AP is
noninterpolated average precision over the indicated cohort. Positive prevalence
is its constant-score baseline. LANL positives match published red-team annotations;
unmatched events are not confirmed benign. External positives are specific to the
source (e.g. generated labels or controlled campaign membership); their definitions
are not interchangeable. A missing arm has no score, not a score of zero.

| Folder | Population and limits |
|---|---|
| [Multi-source training](multisite/ranking.csv), [paired changes](multisite/contrasts.csv) and [individual seeds](multisite/neural_seeds.csv) | LANL vs LANL + separate publisher simulation, identical architecture and protocol. Six arms include standalone graph, no-neighbor, logistic, history XGBoost, graph+tree stack and tree-only stack. RBA takeover and attacker-IP proxy label the same 200,001 rows differently. RBA and Guzu are project-new, not confirmed lateral incidents. Unraveled was previously explored. The 90,000-event time test belongs to a development publisher, not a new site. |
| [Multi-source event-to-group coverage](multisite/chain_coverage.csv) | All 180,000 records matched to original publisher IDs before auditing test groups. First/any/all refer to eligible directed events within groups, not a model assembling an attack path. There were zero strictly host-contiguous multi-edge test groups, so a path-accuracy denominator does not exist here. |
| [New datasets: rank](new_datasets/ranking.csv) and [source coverage](new_datasets/coverage.csv) | Separate, cold-site evaluations of the LANL-frozen temporal GNN, its no-neighbor ablation, logistic, current XGBoost and history XGBoost. Rank 1 is highest noninterpolated AP, with ties sharing a rank. Counts use unchanged LANL cutoffs. One-class, circular or unavailable labels have no rank. The source, event definition and target matter: a positive SSH campaign label is not a confirmed lateral hop. |
| [New datasets: workload](new_datasets/workload.csv) | Authorized, publicly archived organizational SSH records. The eligible population and the actually scored prefix are both shown. Because these logs have no independent incident decision, no true or false alert counts are imputed. |
| [Supervised temporal shadow](supervised_shadow/comparison.csv) and [by day](supervised_shadow/daily.csv) | The same five arms on LANL validation/test and the previously used 90,000-event external simulation. This is a supervised finite-neighborhood GNN, not STAR-TGN, original recurrent TGN or Kev. For the earlier broader-feature XGBoost comparator use the matched LANL table. |
| [authchain](authchain/heldout_techniques.csv) | Two project-authored fixture versions. Within each, five arms cover four held-out technique families at five seeds, at the scenario-specific validation target of 50,000 alerts/million. Of 200 indexed cells, 96 PR curves were reintegrated; 24 STAR-TGN conflicts mean both STAR-TGN aggregate rows are withheld (blank, not zero). Historical synthetic evidence, not independent real incidents. |
| [authchain_path](authchain_path/family_comparison.csv) | Base TGN and GRU on both project-authored fixtures, broken down by the family excluded from fitting. Scores are passive evaluations of archived predictions at the fixture budget (50,000 alerts/million). A family/model cell repeats the same 30 annotated paths over five seeds (150 path-replays); only three seeds retain event-ID chains for direct checks (90 path-replays). These are repeated evaluations, not 150 distinct incidents. |
| [lanl_historical](lanl_historical/means.csv) | Retrospective authentication-only test: 100,700 events, 700 annotation matches, five training seeds on one split. |
| [lanl_validation](lanl_validation/tgn_feature_correction.csv) | Matched one-epoch TGN validation comparisons. These are not held-out test results. |
| [lanl_flow](lanl_flow/matched_full.csv) | Retrospective enriched flow test: 250,050 events, 50 matches. The focused inventory is incomplete (19/55 audited); compare paired seeds only. The fixed XGBoost/TGN blend contains supervised XGBoost. The two hosted logistic rows are checks of controls also reported in the matched comparison. |
| [lanl_kev: matched test panel](lanl_kev/test_panel.csv) | Keep the balanced 104-row validation pilot (52 matches) separate from the retrospective 1,050-row test panel (all 50 matches + 1,000 sampled unmatched events). Reporting unweighted panel AP does not give full-test AP or an operating threshold. Only the tuned Kev and matched-11 logistic share the 256 fit examples and 11 fields. |
| [lanl_kev: frozen queue](lanl_kev/frozen_queue.csv) | Four methods rerank the same events selected by the frozen seed-42 XGBoost score cutoff. Validation: 100 events, 35 of 52 annotation matches. Test: 152 events, 37 of 50 matches. The other 13 matches are unreachable on test. AP is conditional on queue membership and cannot measure whether Kev can detect those 13. |
| [external_synthetic: full test](external_synthetic/full_test.csv) | Eighteen methods or ablations on one public simulation: 90,000 held-out events, 42,300 simulated positives, 15 test days. In-domain and frozen LANL transfer are different training conditions. Neither Kev head has a full-test result in this snapshot. The day-block analysis uses four prespecified arms and measures sensitivity within this stream, not uncertainty across organizations. |
| [external_synthetic: uniform panel](external_synthetic/kev_uniform_panel.csv) | Twenty arms, including released and frozen LANL-tuned Kev, on the same 512 test rows (250 simulated positives). The supplement was fixed after the classical/graph aggregates but before panel outcomes; sampling was uniform without replacement, without using labels. Rankings only: no synthetic Kev fitting, operating point or full-test Kev result. |
| [logistic_tgn_fusion](logistic_tgn_fusion/comparison.csv) | Exploratory frozen-score experiment, seven prespecified arms each on the full LANL flow and simulated test splits. Separate in-domain fits: a chronological validation prefix fits the logistic meta-heads; the nonoverlapping suffix sets their individual cutoffs. Raw baselines are also evaluated with suffix cutoffs here. The TGN backbone is not retrained. |

For the LANL and external-authentication full-test tables, cutoffs are selected
on validation at 1,000 alerts per million, then frozen. The realized test alert count can differ.
Do not compare sampled-panel AP to full-test AP. No deployments or live detection
claims follow from these tables.

### What counts as detecting a path?

Hitting any annotated part of a path, covering its constituent events, and
recovering the entire ordered path answer different questions. Where original
chains were retained, the audit also checks the first recorded event and whether
the first two events occur together in order at the beginning of a reconstructed
path. A first recorded internal event does not establish initial network access.
The [per-seed cells](authchain_path/seed_cells.csv) preserve unavailable checks
as blank, not zero. The [paired family comparison](authchain_path/paired_family.csv)
uses matched fixture/family evaluations. A family excluded from training in these
fixtures is not an independently observed new attack in a real organization.

Across the four families, base TGN hit at least part of 20/600 path-replays on
v1 and 18/600 on v2; GRU hit 29/600 and 26/600, respectively. No exact chain
was recovered in the directly checked seeds. The v2 TGN index records two
exact recoveries at seed 46; the original predicted chains are unavailable
for that seed, so these two cannot be independently reconstructed.

### What does a TGN score add to logistic regression?

On LANL, adding TGN increased test AP by **0.000055** with logistic alone and
**0.013597** with logistic and XGBoost. On the simulation, it decreased AP by
**0.005961** and **0.000012**, respectively. Raw XGBoost ranked best on both
cohorts (AP 0.631668 and 0.962904). Thus adding TGN helped two matched LANL
ablations, but did not beat raw XGBoost or show a gain on both datasets.

The [paired contrasts](logistic_tgn_fusion/contrasts.csv) include whole-day
reweighting summaries, not inferential confidence intervals. The
[per-day breakdown](logistic_tgn_fusion/day_contrasts.csv) preserves undefined
days, and the [coefficients](logistic_tgn_fusion/coefficients.csv) report the
prefix-only fits. Test labels were used for evaluation, not fitting or cutoffs;
earlier baseline aggregate results were already known when this follow-up was planned.

## Data, models and derivation

### Matched comparison figures

Each figure plots every arm for one population/split on a 0–1 AP scale. The dashed reference marks that population's positive prevalence; these cohorts are not interchangeable.

- [Full LANL flow test](figures/lanl_full_ap.svg)
- [LANL matched Kev panel](figures/lanl_kev_panel_ap.svg)
- [Full external authentication simulation](figures/external_synthetic_full_ap.svg)
- [Uniform 512-event simulation panel](figures/external_synthetic_panel_ap.svg)
- [Frozen LANL validation queue](figures/lanl_kev_queue_validation_ap.svg)
- [Frozen LANL test queue](figures/lanl_kev_queue_test_ap.svg)
- [Logistic/TGN score fusion on LANL](figures/fusion_lanl_ap.svg)
- [Logistic/TGN score fusion on the simulation](figures/fusion_external_ap.svg)

### Sources

- LANL: A. D. Kent, *Comprehensive, Multi-Source Cyber-Security Events*,
  Los Alamos National Laboratory (2015), [official dataset record](https://csr.lanl.gov/data/cyber1/).
- Public simulation: codewithdaniel1, [Synthetic Enterprise Auth Logs](https://www.kaggle.com/datasets/codewithdaniel1/synthetic-enterprise-auth-logs),
  [publisher's dataset card / CC BY 4.0](https://github.com/codewithdaniel1/lateral-movement-detection/blob/main/docs/DATASET.md).
  Project transformations include chronological splitting, historical features, model scoring and aggregation.
- Kev: [released Kev-0.8B checkpoint](https://huggingface.co/jaredpalmer/kev-0.8b/tree/bf75a6a8848ea6960ff2ed108d9ed44c2941174f).
  The project's tuned variant retains the frozen backbone and replaces the decision head.

[provenance.json](provenance.json) identifies each output, its generating recipe,
archived reference receipt and SHA-256. No notebooks, credentials, raw event or
prediction records, checkpoints, or provider logs are redistributed here.

## Rebuild after removing this folder

From the retained project root, run `Rebuild-Final-Results.cmd` to create the default
presentation folder, or `Rebuild-Final-Results.cmd --out "D:\review\fresh-results"`
for another **nonexistent** destination. The launcher refuses to replace an existing
folder; it needs the project environment, retained archives and scripts. Only the
presentation output is dispensable: keep `results_final_delivery/`, the historical
evidence directories and all other original project data. The fusion recipe refits
only its small prespecified logistic meta-heads from archived base scores. No base
detector is retrained; nothing is downloaded, submitted or published by this command.

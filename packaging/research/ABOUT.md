# Team 05 | Research review packet

Open **Tracepoint-Research-Paper.pdf** first. The editable LaTeX source ZIP is separate. For exact figures and population definitions, open **results/README.md**, then a CSV from that population. The provenance file records the checksums and how each table was produced. The four prototype screenshots show case review, import and the desktop/mobile observed path context; its executable offline distribution is a separate ZIP.

These results concern retrospective ranking, not live attack detection or automatic remediation. LANL markup is incomplete and the second dataset is a public simulation. Archived experiment artifacts and paper-review materials are intentionally not accessible from the analyst application's API. No private provider log or raw analyst case journal is included here.

For the Phase 2 frozen-expert experiment, compare STAR-TGN Hybrid v3 with the exact mean of the same attention-TGN and GRU in **results/lanl_flow/paired_hybrid.csv** and **results/external_synthetic/full_test.csv**. For the separately trained logistic score combinations, open **results/logistic_tgn_fusion/comparison.csv**. Their graph component is the base TGN, not STAR. In both cases keep the dataset, baseline and operating threshold with every claim.

For independent-source results, start with **results/new_datasets/ranking.csv** and **results/figures/new_dataset_ranks.svg**. These are five LANL-trained models with no target refitting. Read **results/new_datasets/coverage.csv** to see what the labels mean and why some sources are workload-only; the actual site queues are in **results/new_datasets/workload.csv**. The operational prototype does not display research scores.

For the newer **multi-source training** experiment, use **results/multisite/ranking.csv**, **contrasts.csv**, **neural_seeds.csv**, and **chain_coverage.csv** in that folder. They include the frozen TGNN + XGBoost stack and a tree-only stacking control. The primary RBA endpoint has three positives, and the simulation time test is not a held-out site. These are different experiments from the five-arm LANL-frozen rank matrix.

To recreate the comparison tables on the project computer, use **Rebuild-Final-Results.cmd** in the project root. This packet itself is a presentation export, not the training dataset. Journal options are suggestions for the authors and guide, not evidence of submission or acceptance.

For the title's path and unseen-family questions, start with **results/authchain_path/family_comparison.csv**. The seed table identifies which 48 cells retained directly verifiable predicted paths and which 32 are historical summary counts only. An entry hit is the first annotated *internal* transition in a returned path; it is not evidence of initial access to the organization.

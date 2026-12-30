# Research index

[Tracepoint Atlas](../README.md) · [Active checklist](../astra_6.3_plan.md) · [Draft paper](../paper/atlas/source/main.tex) · [Older releases](../docs/editions.md)

Start with the question you want to answer. Each study has its own population, labels and review budget. For example, a review in the LANL ranking audit costs one sign-in; a path review in AuthChain can cover several sign-ins.

## Studies with saved results

| Question | Evidence and methods |
|---|---|
| What did the models see at each sign-in? | [LANL inventory](atlas_lanl/README.md), [paired sign-in and traffic models](atlas_joint/README.md), [event rankings and source recurrence](atlas_events/README.md) |
| How does earlier activity affect the result? | [Seven selected intervals](atlas_stream/README.md), [retention and message ages](atlas_retention/README.md), [external history](atlas_external_history/README.md) |
| What happens when training omits an attack family or input combination? | [Held-out AuthChain families](atlas_families/README.md), [static baselines](atlas_static/README.md), [type holdouts](atlas_novelty/README.md), [identity changes](atlas_stress/README.md) |
| Which simulated paths are worth reviewing? | [Mixed-family queues](atlas_decoder/README.md), [replication across 100 timelines](atlas_replication/README.md), [authorization lookalikes](atlas_exchange/README.md) |
| What transfers to another source? | [Synthetic Enterprise, RBA and the initial Unraveled sample](atlas_public/README.md), [all 14 Unraveled exports](atlas_unraveled/README.md), [history checks on the expanded sample](atlas_unraveled/retention/README.md) |
| What can the logs establish independently? | [PicoDomain route coverage](atlas_route/README.md) shows which transitions sensors observed. [Service receipts](tracepoint_atlas/README.md) identify two events in a benign transaction. |
| Can a fresh fit reproduce an archived one? | [Checkpoint investigation](atlas_lineage/README.md) documents initialization and replay differences. Keep the fresh fits and original family results separate. |
| How do I inspect a local example? | [Batch scorer and input format](atlas_cli/README.md), [example Markdown](atlas_cli/example/review.md), [JSON details](atlas_cli/example/review.json) |

Supporting reading: [literature](atlas_review/literature.md), [datasets](atlas_review/datasets.md), [validity](atlas_review/validity.md) and [manuscript review](atlas_review/manuscript_check.md).

## Studies awaiting full data

The [30-day protocol](atlas_continuous/PROTOCOL.md) keeps memory across the training, validation and test boundaries. The [pilot audit](atlas_audit/README.md) and [sampled parity results](atlas_continuous/parity.json) check the implementation. The full population still needs to be extracted and verified against the [recorded inputs](../data/raw/download_receipt.json).

| Dependency | Planned analysis |
|---|---|
| Authentication and annotation archives | Check counts, chronology, matching and the ambiguous tag. Separately, read through the [full 58-day release](atlas_horizon/README.md) for the [pre-campaign evaluation](atlas_precampaign/README.md). |
| Completed network flows | Pair authentication-only and joint fits. [Reverse otherwise tied records](atlas_audit/TIE_DESIGN.md) to measure changes in stored history and decisions. |
| Continuous score ledgers | [Separate history from queue size](atlas_factorial/DESIGN.md) and [hold scores fixed while changing competition](atlas_competition/DESIGN.md). |
| Verified histories and new weights | [Compare equal-size retention policies](atlas_writes/PROTOCOL.md) and [repeat external transfer](atlas_new_transfer/README.md). |

## Verification

From the repository root, use Python 3.11 or newer for these read-only checks of the saved evidence. Each command covers a separate claim. None downloads data or refits models.

```powershell
python -B -S research/atlas_joint/verify.py
python -B -S research/atlas_joint/verify_exposure.py
python -B -S research/atlas_events/verify.py
python -B -S research/atlas_stream/verify.py
python -B -S research/atlas_replication/verify.py
python -B -S research/atlas_exchange/verify.py
python -B -S research/atlas_unraveled/verify.py
python -B -S research/atlas_lineage/verify.py
python -B -S research/atlas_cli/verify.py
```

The CLI verifier also compares browser calculations when Node.js is available. To exercise the actual standalone HTML on desktop and phone layouts, install the dashboard development dependencies and Chromium once, then run the browser test:

```powershell
npm --prefix dashboard ci
.\dashboard\node_modules\.bin\playwright.cmd install chromium
node scripts/verify_atlas.cjs
```

After editing [the viewer](../demo/atlas/), `python -B scripts/build_atlas.py` replaces the standalone HTML in `delivery/atlas/`. Repeat the browser test after rebuilding. The [review archive builder](../scripts/package_atlas_review.py) has additional release requirements, including the paper, study guides and completed evidence.

## Earlier research

- Journal: [replication code](journal_replication/), [review policy](journal_review_policy/README.md), [external comparisons](journal_external/README.md) and [Windows transfer](journal_windows_transfer/README.md).
- Incident triage: [GUIDE organization holdout](guide_org_v1/README.md) and [Kev comparison](guide_kev_v1/README.md). This evaluates incident classification at unseen organizations, a separate outcome from path recovery.

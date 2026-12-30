# Locked archived path-first analysis

Choices below are locked before the Phase 3 scoring run. This is a retrospective
regression experiment: both PicoDomain views are known assessments of **one**
published site and one documented path; the AuthChain future partition is a
project-generated positive control, not an external site. No target labels fit
a learner, choose a rule, or choose a budget; no new blind holdout is claimed.

- Causal proposal input: frozen archive event rows before any alert threshold.
  Include successful non-self directed authentication rows; in the separate
  transport view admit completed TCP records, labeled network-only even though
  the legacy model adapter puts the completion bit in a field called `success`.
  Failed auth rows still inform the inherited event models, but are not path
  edges. Continue only within the same site, strictly increasing observation
  and replay-cut clocks (no independent order inside a tied group here).
  A path may span shifts, must be noncyclic, have 2–6 hops, and each hop gap is
  at most 24 hours. Per ending event and length keep 32 continuations, preferring
  independently linkable equal adjacent sessions/accounts, then shortest elapsed
  span, then lexicographic tuple of site-scoped evidence-ID SHA-256 hashes.
  The frozen event exports expose no approved session/account fields, so that
  first criterion is inactive in this experiment. Keep proposed/retained/pruned
  counts by length. Retained candidates ending at the same event and length
  are alternative predecessors; neither adjacency nor an alternative proves
  a verified causal link. This generator never accepts scores or labels.
- Retain the frozen multi-source event probabilities (finite-neighborhood TGNN
  seed 42–44 mean, history XGBoost, and TGNN+XGBoost event stack). Each ranks the
  shared paths by its minimum constituent event probability. The transparent
  baseline uses the minimum `1 / (1 + prior eligible directed-pair count)`
  over the path, updated only after a tied replay-cut group has scored; no
  fitted rarity model. These are event-score aggregations, **not** learned path
  heads. There are no independently adjudicated development path labels and
  matched hard-benign control paths in this analysis.
- Use **retrospective** top five distinct directed host routes per 8-hour shift,
  with shift assigned by last replay-cut time (floor into UTC 00/08/16 shifts;
  AuthChain uses relative 8-hour blocks). Deduplicate identical routes within a
  shift by keeping the best evidence sequence, highest bottleneck first and
  then lexicographically lowest stable candidate SHA-256; one representative
  per route. The same order ranks those representatives, including ties.
  Never fill beyond the available distinct routes. Fixed PicoDomain denominator
  is all nine 8-hour shifts overlapping the three published UTC dates 19–21
  July 2019, not nine asserted continuously healthy shifts. AuthChain is the
  single relative shift intersecting the frozen future span [147600, 172800).
  No threshold and no online admission or latency claim; exact dedup and top K
  use end-of-shift hindsight. Keep zero-proposal shifts and boundary ties.
- Persist sealed label-free predictions before the separate evaluation phase.
  The input is the frozen event-score Parquet, pinned by its historical
  prediction receipt and an expected file digest; truth reads the separate
  historical audit only after verifying the Phase 3 prediction digests.
  Public truth is the fixed publisher-derived host/time interval already in
  Phase 2 (including its locked ±60 s timing allowance), not session-
  adjudicated truth. AuthChain matches opaque author event IDs. Exclude paths
  with explicit failed hops from the completed-path endpoint and show their
  denominator separately. No absence-of-annotation negatives.
- Report documented → individual hops observable → order-observable ceiling →
  generated → ranked (retained representative before budget) → reviewed.
  The order ceiling has no beam, hop-length, or 24-hour bound, but obeys
  directed hop compatibility and both strict clocks (one archived clock used
  twice here). Report exact one-to-one path matches on direction, evidence,
  order and length, first route-start matches and longest compatible prefix;
  component hop observations may appear separately in reverse order and do
  not establish an ordered path. Maximum one-to-one matching prevents an
  identical proposal counting twice. For non-exact diagnostics, prefixes can
  overlap between references. Unmatched reviewed paths are unsupported by the
  available reference, not verified false alarms. An empty denominator is NA.

This is not the prospective Gate 4 panel (no labels, budget staffing validation,
independent adjudication or new holdout), and is not the Gate 5 deployed scorer.
Use the archived availability/timestamp proxy for ordering only. No event
threshold promotion, attack execution, or live collection is in this analysis.

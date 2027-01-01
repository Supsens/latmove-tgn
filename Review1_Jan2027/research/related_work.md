# Related work, novelty and comparability

Checked on 1 January 2027. Keys in `[brackets]` are entries in `references.bib`. Works without a key are linked only.
Numbers are copied from the primary source unless marked. "Analysis" marks our own reasoning, not a published result.

## 0. Short answer

- **Points 1-5 of the plan are each already published, in whole or in large part.** None can be claimed as a first.
- **Evidence flow:** we found no paper that moves e-values along an authentication or other temporal interaction graph, conserves them when splitting, and bounds expected false alarms. That is the only part with a plausible novelty claim.
- **Its core mathematics is not new.** Rovatsos, Zou and Veeravalli (2020) already keep one Shiryaev-Roberts statistic per network node, pass it along network edges with weights, and prove that the total minus time is a martingale. Evidence flow is an extension of that idea and of e-detectors. Say so in the paper.
- **The guarantee as worded is not yet correct.** It needs three repairs (section 3.3): burn wealth at each alarm, use p-values valid given the acting host and user, and do not multiply host wealth by a "source given user" surprise.

## 1. Closest works

| # | Work | What it does | Data and protocol | Headline result (as reported) | How the plan differs |
|---|---|---|---|---|---|
| 1 | Bowman et al., RAID 2020 `[bowman2020detecting]` | Node embeddings plus a logistic link predictor; flags low-probability logins | LANL; trains on 40 days without reported malicious activity, tests on the 18 days with it (not chronological) | TPR 85%, FPR 0.9% (635 TP, 107,960 FP) | Chronological, continuous-time, budgeted alerts |
| 2 | Hopper, USENIX Sec. 2021 `[ho2021hopper]` | Infers login paths and the causal user; scores a path by how rare its features are historically; **operator sets a daily alert budget** | Private Dropbox logs, 15 months, >780M logins | 94.5% of attacks, <9 alerts/day | Learned temporal model; stated false-alarm bound; public data |
| 3 | Euler, NDSS 2022 `[king2022euler]` | GCN + GRU temporal link prediction | LANL, NTLM only, 30-minute snapshots with merged edges | Link detection AUC 0.9912, AP 0.0523 | No snapshots; every event scored |
| 4 | Argus, IEEE S&P 2024 `[xu2024argus]` | Message passing + GRU with edge features and an AP-oriented loss | LANL, NTLM only, 1-hour snapshots, first 14 days, flow features | AP 0.3227, AUC 0.9983 | Full stream, 58 days, no flow features |
| 5 | Jbeil, IEEE S&P 2024 `[khoury2024jbeil]` | Continuous-time TGN-style, self-supervised, inductive | LANL and others; link-prediction style scoring | Inductive AUC 99.73% with 30% of nodes unseen | **Closest base model.** We score real red-team labels, not real-versus-sampled edges |
| 6 | Boucek and Husak, CNSM 2025 `[boucek2025replication]` | Replicates Jbeil; finds the released evaluation ignored malicious labels | LANL, split before the first anomaly | AUC 0.659, TPR 0.401, precision 0.0000688 | Use this, not row 5, as the realistic expectation |
| 7 | PIKACHU, NOMS 2022 `[paudel2022pikachu]` | Temporal walks + GRU autoencoder | LANL, 1-hour snapshots, trains on first 40 h, benign users downsampled | TPR 95.1%, FPR 5.05%, AUC 0.94 | No downsampling |
| 8 | LMDetect, 2024 `[zhou2024lmdetect]` | **Supervised** time-aware subgraph classifier | LANL sample: 17,000 benign, 400 malicious | F1 99.03, AUC 99.99 (%) | Unsupervised; true prevalence |
| 9 | LARES, ACSAC 2026 `[bilot2026lares]` | Finds the source host first, then clusters its outgoing edges | LANL, trains on first 39 h, tests to day 14, merged edges | 247 TP, 104 FP (precision 0.70, recall 0.61) | Evidence accumulates across hosts and users; strongest recent baseline |
| 10 | Larroche, ANUBIS 2026 `[larroche2026fair]` | Harmonised LANL protocol: first 41 h for training, all remote logons afterwards | 369,569,626 test events, 702 malicious | AP in **percent**: Euler 0.02, Argus 0.09, Pikachu 0.00 | **We adopt this protocol; we did not invent it** |
| 11 | AuthBench, Zenodo 2026 `[adamou2026authbench]` (not peer reviewed) | Ten label-free detectors ranked by alert budget on Larroche's event set; also measures alert volume for thresholds fixed in advance | Same event set, 162 campaigns | No campaign detected at 10 alerts/day; PCA set for 10/day raised 149/day | **Closest evaluation precedent.** We add a bound and path scoring |
| 12 | CADENCE, AISec 2019 `[amin2019cadence]` | Probability of one login field given the others; score is -log p | LANL fields: source user, source and destination computer, auth type | PR-AUC varies by sampled subset (see paper) | **Same multi-view idea.** We use a temporal graph memory |
| 13 | DECADES, 2021 `[larroche2021decades]` | Conditional prediction per field, **p-value per field**, averaged log p-values, daily investigation budget | LANL, 8 days train, 5 days test | Detection rate at 10,000 events/day: 0.482 | **Closest to points 2 and 3.** We add memory, calibration and path flow |
| 14 | Heard and Rubin-Delanchy, ISI 2016 `[heard2016dirichlet]` | Sequential predictive p-values per connection, combined per source by Fisher's method | LANL, 16,230 source computers | Red-team host ranked fifth | **Closest LANL statistics.** Node-level, no flow between hosts |
| 15 | Neil et al., Technometrics 2013 `[neil2013scan]` | Online scan statistics over stars and **paths** in a computer network | Enterprise network data | n/a | **Path statistics for attacker traversal start here** |
| 16 | NoDoze, NDSS 2019 `[hassan2019nodoze]` | Spreads rarity scores over a provenance graph; ranks by path score | 364 alerts | 86% fewer false alarms | Same intuition, no error bound |
| 17 | Rovatsos et al., 2020 `[rovatsos2020moving]` | Detects an anomaly moving along network edges; node-wise "dynamic Shiryaev-Roberts" statistic | Sensor-network simulations | Mean time to false alarm at least the threshold | **Closest mathematics.** Needs known densities and transition matrix, synchronous samples |
| 18 | E-detectors, 2024 `[shin2024edetectors]` | Nonparametric change detection by summing e-processes started at every time | Statistical theory | Run-length control without a parametric model | We add routing over hosts and users |

Supporting works:
- TGN `[rossi2020tgn]` is the base architecture. EdgeBank `[poursafaei2022edgebank]` is the memorisation baseline that must be run.
- Kairos `[cheng2024kairos]` already uses a TGN for provenance-based intrusion detection.
- Conformal anomaly detection: `[laxhammar2014online]`, `[bates2023testing]`. Drift: ACI `[gibbs2021aci]`. Conformal test martingales: `[vovk2021testing]`. The p-to-e calibrators come from `[vovk2021evalues]`.
- The dataset citation is `[kent2015lanl]`.
- Conformal intrusion detection already exists. CoFIDS `[hadi2026cofids]` holds out whole attack families under a target false-positive rate. We read its abstract-level record only. Also [FIRCE](https://arxiv.org/abs/2605.01962) and [STA-GNN](https://arxiv.org/abs/2603.10676).
- CADES (Zhang et al., "Conformal Anomaly Detection in Event Sequences", ICML 2025) gives conformal anomaly tests for continuous-time event sequences. NCPNet (KDD 2025, doi 10.1145/3711896.3737064) and ProtoCP (KDD 2026, doi 10.1145/3770855.3818061) apply conformal methods to temporal graphs.
- [RECAL](https://arxiv.org/abs/2609.16462) fuses relation-specific empirical p-values with Fisher's method on provenance graphs.
- [Tuor et al. 2018](https://arxiv.org/abs/1712.00557) scores LANL log lines by per-field negative log-likelihood.
- A 2012-priority Los Alamos patent ([US9825979](https://patents.google.com/patent/US9825979)) turns path scores into p-values and gives an example threshold aimed at about one alarm a day.
- A Rapid7 patent ([US11606378B1](https://patents.google.com/patent/US11606378B1/en)) scores time-ordered login paths with online quantile rules.

## 2. NOVELTY

### 2.1 Point by point

| Planned point | Status | Already in |
|---|---|---|
| 1. Full unsampled LANL stream, continuous time | **Published** | `[larroche2026fair]`, `[adamou2026authbench]`; continuous time in `[khoury2024jbeil]`. User memory on the edge is a modest design variant |
| 2. Self-supervised multi-view surprise | **Published** | `[amin2019cadence]`, `[larroche2021decades]`, Tuor 2018; TGN self-supervision in `[khoury2024jbeil]`. Doing both in one model is an engineering combination |
| 2b. Explanation = which view was surprising | **Published** | Tuor 2018 decomposes scores per field |
| 3. Calibrated p-values, operator-set budget | **Published separately** | p-values `[heard2016dirichlet]`, `[larroche2021decades]`; budget `[ho2021hopper]`; conformal IDS `[hadi2026cofids]` |
| 4. Time-respecting path score | **Published** | `[neil2013scan]`, `[ho2021hopper]`, `[hassan2019nodoze]`, both patents |
| 5. Budgeted evaluation, requested versus realised alerts | **Published (preprint)** | `[adamou2026authbench]`. Held-out families with a false-positive target: `[hadi2026cofids]`, on other data |
| Evidence flow | **No match found; direct extension of known theory** | Section 2.2 |

### 2.2 Does evidence flow already exist?

**In this exact form, we found nothing. The underlying device exists.**

- **Same device, other setting.** The dynamic Shiryaev-Roberts test in `[rovatsos2020moving]` updates each node's statistic from its neighbours' previous statistics, weighted by transition probabilities, then multiplies by that node's likelihood ratio. The total minus time is a martingale. This is evidence flow with known densities and a fixed sensor graph.
- **Same guarantee, no graph.** E-detectors `[shin2024edetectors]` replace likelihood ratios with e-processes. [Dandapanthula and Ramdas 2025](https://arxiv.org/abs/2501.04130) treat many streams; their abstract describes no routing between streams. [Ramdas 2026](https://arxiv.org/abs/2612.19498) states the n/b bound on the chance of any alarm by time n.
- **Same words, other meaning.** [Hartog and Lei 2025](https://arxiv.org/abs/2501.09015) use e-values on a graph of *hypotheses*, not on a data graph.
- **What remains:** routing set by the observed logins instead of a known transition matrix, e-values calibrated from a learned temporal model instead of known densities, joint host and credential wealth, a bound on the *number* of alarms after resets, and the security application.
- **Limits of the search:** web and arXiv searches on e-processes on graphs, multi-stream e-detectors, network quickest detection, conformal e-tests for intrusion detection and risk propagation in triage. This is not proof of absence. Write "to the best of our knowledge", never "the first".

### 2.3 LANL p-value papers that must be cited

1. `[heard2016dirichlet]`: sequential p-values combined per source host. The closest.
2. `[sannapassino2019pitman]`: Pitman-Yor version comparing several p-value combiners.
3. `[neil2013scan]`: path and star scan statistics.
4. `[turcotte2016poisson]`: Poisson factorisation on LANL credentials. We did not confirm that it combines p-values, so do not say that it does.
5. `[larroche2021decades]`: per-field p-values from a learned model.

### 2.4 Safest wording

> We adapt Shiryaev-Roberts-type change detection to authentication streams. Calibrated surprises from a temporal graph network are converted to e-values, and the accumulated evidence is routed between hosts and credentials along observed logins. Under a stated conditional-validity assumption, the alarm threshold follows from an alert budget without labelled tuning. We test the assumption by comparing requested and realised alert volume on the full LANL logon stream.

Do not write: "first conformal lateral movement detector", "first alert-budget evaluation", "guaranteed false-alarm rate" without the assumption, "zero-day detection", or "state of the art".

### 2.5 Smallest changes that keep the contribution defensible

1. Cite `[rovatsos2020moving]` and `[shin2024edetectors]` where the recursion is introduced, and state the difference.
2. Apply the three repairs in section 3.3 and prove the corrected proposition.
3. Include the decisive ablation: same e-values, **no routing**. If routing does not help, the contribution is not supported.
4. Run simple baselines: Fisher per source host, pair rarity or EdgeBank, distinct computers per user-day, and NoDoze-style diffusion.
5. Report requested versus realised alerts per day, including the worst day.

## 3. Evidence flow: what the guarantee needs (analysis)

### 3.1 Corrected statement

For login s to d by credential u, let A = (1 + W_s + W_u) e. Set W_s and W_u to zero, then:
- if A >= B, raise an alarm and **discard A**;
- otherwise add shares of A to s, d and u, with non-negative fractions summing to at most 1.

Assume E[e | past, s, u] <= 1 for benign logins. Let N_n be the number of alarms. Then the expected value of (total wealth + B N) rises by at most 1 per event, so **E[N_n] <= n/B**, for any topology.

### 3.2 What the bound does not say

- It covers benign traffic only. It promises nothing about detection.
- It bounds an *average*. A single day can exceed the budget.

### 3.3 Three repairs

| Problem | Effect in our toy simulation (n/B = 100 allowed) | Repair |
|---|---|---|
| Wealth kept after an alarm | 645 alarms on average | Discard A at each alarm (44 alarms) |
| p-values uniform overall but not for each host | 222 alarms, even with the reset | Calibrate within groups, for example by host activity or type |
| "Source given user" surprise multiplied by W_s | 298 alarms, even with the reset | Use A = (1 + W_u) e_all + W_s e_cond, where e_cond uses only views valid given s and u (46 alarms) |

The third case matters because "source given user" is one of the planned views. Given s, that p-value is no longer uniform. Servers collect wealth as destinations, so one unusual but benign login *from* a server triggers an alarm.

Simulation: 200 hosts, 20,000 events, B = 200, equal thirds, calibrator e = 0.5 p^(-0.5), 40 to 60 runs. It is a sanity check on invented traffic, not a LANL result.

### 3.4 Other risks

- **Power.** The LANL test period has about 6.5 million remote logons a day (369,569,626 over 57 days), so 10 alerts/day needs B near 650,000. With one million calibration scores and the calibrator above, one event gives e of at most about 500. No single login can alarm. By the same arithmetic, two maximal hops by the same user, with equal thirds, reach about 170,000, so about three near-maximal hops are needed.
- **Feedback.** The model's memory is updated by the stream it scores. [Han and Qu 2026](https://arxiv.org/abs/2608.30502) report a conformal martingale that always alarmed on drift-free data when scores came from the monitored filter.
- **Drift and short training.** In `[adamou2026authbench]`, thresholds set on the first 41 hours overshot by roughly ten times for PCA.
- **Ties and bursts.** LANL timestamps are whole seconds and logins repeat, which breaks exchangeability.

## 4. COMPARABILITY

Planned protocol: train on the first 41 hours, score every later remote logon, report event-level metrics.

| Published result | Comparable? | Reason |
|---|---|---|
| `[larroche2026fair]` harmonised table | **Yes**, if the event set matches (369,569,626 events, 702 positives) | Same protocol. Values are percentages: 0.09 means 0.0009 |
| `[adamou2026authbench]` harmonised table | **Yes**, if campaign grouping also matches | Same event set. Mark as a preprint |
| `[boucek2025replication]` | In kind only | Similar pre-anomaly split, different preparation |
| `[larroche2021decades]` | In kind only | 8/5-day split and process events |
| `[ho2021hopper]` | In kind only | Private data; one alert anywhere on an attack counts |
| `[king2022euler]`, `[xu2024argus]` original numbers | **No** | NTLM only, merged snapshot edges; Argus stops at day 14 |
| `[bilot2026lares]` | **No** | 14 days, merged edges |
| `[khoury2024jbeil]` | **No** | Separates real from sampled edges |
| `[bowman2020detecting]` | **No** | Training days chosen using the labels |
| `[paudel2022pikachu]`, `[zhou2024lmdetect]` | **No** | Benign traffic downsampled |
| This project's earlier AP of 0.73-0.75 | **No** | Sampled rows. On full 12.55M-row prefixes it fell to 0.00006-0.00028 |

Rules for the paper:
- Do not put "No" rows in the same results table as ours. If shown, use a separate table headed "reported under other protocols".
- Re-run baselines on our event set instead of copying numbers.
- State the base rate (about 1.9 in a million) next to every AP.
- LANL has one red-team operation, launched almost entirely from one host. It cannot support claims about unseen attack families. Those claims rest on the simulator and must be labelled as simulated.
- Expect low recall at 10 alerts/day. A negative result with honest calibration is still reportable.

## 5. Not confirmed

- CoFIDS full text (journal site did not respond) and its achieved false-positive rates.
- LARES page numbers and DOI. The table values come from text extraction of the authors' preprint.
- CADENCE exact PR-AUC values, because the table did not extract cleanly. Read the PDF before quoting any.
- The NDSS PDF of Euler says "Temporal Link Prediction"; Crossref says "Temporal Graph Link Prediction". We follow the PDF.

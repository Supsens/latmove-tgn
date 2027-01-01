# FACTS: the single source for slides, guide and paper

Use only what is here or in `results/`. If a number is not in either place, do not write it. Mark it `PENDING` instead.

## Project
- Title: Temporal Graph Neural Network for Detecting Multi-Stage Lateral Movement and Generalizing to Unseen Network Attacks
- VNR Vignana Jyothi Institute of Engineering & Technology (Autonomous), Department of CSE (AIML & IoT), R&AI. Team 05. Guide: Ms. Ch. Divya. Coordinator: Ms. V. Manjula. HoD: Dr. Sagar Yeruva.
- Team: Ch. Pranava Sri (23071A66E3), M. Bala Rohith (23071A66H8), Supriyo Senapati (23071A66K2), E. Deepak (24075A6618)
- Event: Major Project Phase-II Review-I (Implementation Review-1), 2 January 2027. No specific suggestions were recorded at the previous review.
- System name: **TRAIL** (Temporal Risk Aggregation for Identifying Lateral movement)

## Problem
An intruder who gets into one computer logs in from machine to machine (lateral movement). Each login looks normal alone. The chain is the attack.

## Method, in order
1. **Ingest and graph builder.** Hosts are nodes. Each login or flow is a directed, time-stamped edge. Credentials (accounts) travel on the edge.
2. **Temporal memory encoder (TGN).** A GRU memory for every host and every credential, attention over the 10 most recent neighbours, fixed random codes instead of learned ids (so unseen hosts work), and exact pair memory (have these two met before, how often, how recently). 176,091 parameters on logins, 202,785 on flows.
3. **Three surprise heads**, trained with no attack labels. Source and destination: tell the real machine from random ones. Manner: predict the login type: *source* (does this account use this machine?), *destination* (does this machine go there?), *manner* (is this login type usual?).
4. **Calibrator (conformal).** p = (1 + number of earlier scores at least this high) / (1 + n), compared only with similar machines or accounts over the previous 3 days.
   **Repeat discount.** p' = min(1, p (1 + r)). r is a fading count of earlier events, equally odd or odder, of the same account (source view) or the same source machine (other two views). p' is never below p, so a valid p stays valid. Reason: on days 2 to 7 the first design raised about 3,300 alarms a day with a budget of 20, because busy machines repeat the same odd action. Along an attack path the source machine changes at every hop, so the discount in the last two views does not build up.
5. **Evidence flow.** Each p-value becomes an e-value, g(p) = (1 - p + p ln p) / (p (ln p)^2). Hosts and credentials hold evidence W. For a login s to d by u:
   A = (1 + W_u) * e_all + W_s * e_cond. A is split between s, d and u (shares sum to at most 1). If A >= B, raise an alarm and discard A. This alarm rule is used on logins (LANL, LANL-Chains, demo). On the two flow datasets each flow is ranked by its own e-value and the cutoff is the 99% point of harmless calibration flows.
   e_all averages all three views. e_cond averages destination and manner only, because the source view is not valid once the source is known.
6. **Guarantee.** If E[e_all | past, u] <= 1 and E[e_cond | past, s, u] <= 1 for harmless events, then expected alarms in n events <= n / B, for any network shape. So for a budget of k alarms a day and N events a day, B = N / k. N counts stored rows (first use of a login key per hour), not raw logins. Evidence also fades with time (half-life 6 or 24 hours, chosen on days 2 to 7). It limits false alarms on average for harmless traffic only. It does not promise detection. Real traffic breaks the assumption to some degree, so we measure the real alarm rate.
7. **Case builder and explainer.** Walks back along the evidence to list the path in order, with a plain reason for each step.

Checked by tests (`code/tests`, 25 passing): the bound holds in simulation for random, star, chain and two-host graphs; changing future events never changes past scores; piecewise and one-pass evidence are identical; metrics match scikit-learn.

## What is and is not new
- To the best of our knowledge, new: moving e-values along a temporal login graph between hosts and credentials, with the alarm threshold set directly from an alert budget.
- Not new, must be credited: TGN (Rossi 2020), Jbeil (Khoury 2024), Shiryaev-Roberts statistics on network edges (Rovatsos 2020), e-detectors (Shin 2024), LANL p-value combination (Heard and Rubin-Delanchy 2016), daily alert budget and login paths (Hopper, Ho 2021), full-stream LANL protocol (Larroche 2026). See `research/related_work.md`, keys in `research/references.bib`.

## Datasets
| Dataset | Size used | Attacks | Role |
|---|---|---|---|
| LANL (real enterprise, 58 days, 73 GB log) | all 369,569,626 remote logins, 16,159 hosts, 39,148 accounts; stored as 76,259,929 rows (first use of a login key per hour) | real red team: 702 logins, first at second 150,885; 683 of 715 listed keys start from host C17693 | real-world detection |
| NF-UNSW-NB15-v3 | 2,365,424 flows, 44 hosts | 9 families, 127,693 flows | unseen attack families |
| NF-CICIDS2018-v3 | 20,115,529 flows, 205,801 hosts | 14 families, 2,600,903 flows | unseen attack families at scale |
| LANL-Chains (ours) | attacks planted in real LANL traffic | 6 strategies with exact known paths | path reconstruction |

Protocol: LANL is fitted on the first 34 hours, validated on hours 34 to 38, used from hour 41. Days 2 to 7 guide design. Days 8 to 29 are the final test. No labels are used in fitting or calibration. Labels and alarm rates of days 2 to 7 were used in design: the first design raised far too many alarms there, so the repeat discount was added, and then the evidence settings were picked from a grid by a rule written down before the run. On flows, attack flows are removed from the fitting period (clean training data is assumed).

**Case book.** An alarm joins an open case if the same host or account already raised an alarm there, or its trail shares a step. After a case opens, a later surprising login joins it when both its account and its source machine are already in the case.

**Known-route condition (UNSW, CIC).** In the raw files attackers use addresses never seen in normal traffic, so a rule that only asks "first time?" catches everything. We re-route attack flows onto machine pairs that already exchange normal traffic, so only behaviour can reveal them.

## Why the earlier version was replaced
On a hand-picked sample the earlier model had average precision 0.73 to 0.75. With every login put back it fell to 0.016 to 0.069 and raised 182,032 to 235,938 alerts. It was trained on a sample rich in attacks and its cutoff was set on that sample.

## Publication status (truthful wording)
Manuscript in IEEE conference format prepared; **not yet submitted**. Target: IEEE CSR 2027 (deadline 9 March 2027, 6 pages). Backup: IEEE LCN 2027 (2 May 2027). To be submitted after guide approval.

## Honest points to state
- On NF-UNSW, XGBoost trained WITH attack labels ranks attacks better than TRAIL by average precision, also for families removed from its training data. But at a cutoff meant for 1% false positives it gives about 19%. TRAIL needs no attack labels. Compare them by average precision, never by recall alone.
- XGBoost (with labels) beats TRAIL in all 9 UNSW families by average precision.
- **On the original UNSW addresses TRAIL is not the best method** (one run): average precision 0.563, against 0.998 for plain TGN, 0.980 for the static GNN and 0.843 for the pair-rarity rule. Attackers there use addresses never seen before, which makes the test easy for other methods. We designed the known-route condition ourselves, after seeing that a simple rule solves the original files. TRAIL leads the label-free methods only in the known-route condition. Always say both.
- Why TRAIL loses there (checked on the scores, seed 0): its destination view ranks attacks no better than chance (average precision 0.06; random is about 0.09), and the three views are averaged, so 9,080 harmless flows enter its top 20,000. We did not change the formula after seeing this, because that would be tuning on test data. A weighted combination is future work.
- Evidence flow on single UNSW flows: it ruins the ranking on known routes (0.730 to 0.093) and helps on original addresses (0.563 to 0.846). It is meant for building cases in large login networks, not for ranking single flows.
- "Pair rarity (rule)" is a simple count rule in the style of EdgeBank.

## Results
Read `results/summary.json` and `results/console.json` when they exist. Until then write `PENDING`.

Training settings: UNSW 4 epochs, CIC 3 epochs, batch 2048. LANL 30-day run: 3 epochs, batch 4096. LANL demo and chains use the same model as the 30-day run, seed 0.

## Results added 1 January, 10:40 (real data)
- LANL-Chains, 50 alarms a day: TRAIL finds 36 of 72 attacks and rebuilds 42% of hops; "alert, then link" 14%; best case fan out 89%, worst low and slow 10%.
- CICIDS2018 known routes, one run: plain TGN 0.282, TRAIL 0.174. TRAIL loses here. XGBoost on left-out families: mean AP 0.98.
- Demo on real LANL: 81,061 rows a second on the laptop GPU. Real red-team day: the alarm rule does not fire on the attacker (any budget up to 200); the daily list puts the attacker's machine C17693 3rd to 4th of about 11,000.
- LANL daily list of 10, days 8 to 29: seed 0 covers 82% of red-team logins, seed 1 covers 0%. Never quote 82% alone.
- Safe demo attack: admin theft, 7 hops, 2 minutes apart (12 of 12). Admin theft, 4 hops, 10 minutes apart: 0 of 12.

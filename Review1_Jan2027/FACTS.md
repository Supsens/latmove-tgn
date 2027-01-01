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

8. **Swarm watch (level 2, added 1 January).** For attacks that leave no path. Fisher's method joins the three discounted p-values of a login into one. Counter 1, *scattered*: most logins within 30 minutes with joint p <= 24/N whose machines and accounts are all different. Counter 2, *shared key*: most machines within 30 minutes from which one account made logins with joint p <= 240/N. Alarm when a counter beats its highest hourly value in the 72 hours, among the last 168, whose login count is closest. If the hours are exchangeable: at most 48/73 = 0.66 false alarms a day, for any number of agents. No labels, no training. Designed on days 3 to 7, frozen before any swarm result of days 8 to 29 was seen. The path results of days 8 to 29 were already known then; the paper says so.
9. **Response.** Lock the accounts, disconnect the machines, or ask for a second factor on every unusual login for two hours. TRAIL never changes a real network. It shows the cost for other users and writes a PowerShell script (`-WhatIf`) for an administrator.

Why level 1 cannot see a swarm: with the frozen settings one login reaches A <= 60 and two linked logins A <= 2,580, while B is about 75,000 at 20 alarms a day. So an alarm needs at least three linked logins, unless evidence of other traffic is met.

Checked by tests (`code/tests`, 34 passing; `prototype/tests`, 24 passing): the bound holds in simulation for random, star, chain and two-host graphs; changing future events never changes past scores; piecewise and one-pass evidence are identical; metrics match scikit-learn.

## What is and is not new
- To the best of our knowledge, new: moving e-values along a temporal login graph between hosts and credentials, with the alarm threshold set directly from an alert budget.
- To the best of our knowledge, new: swarm detection tested on real logins, and a measurement of what a response still prevents. Closest earlier idea: Javed and Paxson 2013, who count failed logins of a whole site.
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
"TRAIL: Detecting Multi-Stage Lateral Movement and Agent Swarms with Temporal Graph Networks". Manuscript in IEEE conference format prepared; **not yet submitted**. Target: IEEE CSR 2027 (deadline 9 March 2027, 6 pages). Backup: IEEE LCN 2027 (2 May 2027). To be submitted after guide approval.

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
- CICIDS2018 known routes, mean of two runs: plain TGN 0.347, TRAIL 0.194. TRAIL loses here. XGBoost on left-out families: mean AP 0.98.
- Demo on real LANL: 81,061 rows a second on the laptop GPU. Real red-team day: the alarm rule does not fire on the attacker (any budget up to 200); the daily list puts the attacker's machine C17693 3rd to 4th of about 11,000.
- LANL daily list of 10, days 8 to 29: seed 0 covers 82% of red-team logins, seed 1 covers 0%. Never quote 82% alone.

## Agent swarms (final, two models, 810 simulated swarms each, days 8 to 29)
24 logins within 30 minutes, every agent with its own stolen account. Caught = at least half of the counted logins belong to the swarm.

| Agents | Path rule, 20 alarms a day | Swarm watch |
|---|---|---|
| 1 | 100% | 95% |
| 2 | 100% | 98% |
| 4 | 97% | 97% |
| 8 | 17% | 68% |
| 12 | 5% | 72% |
| 24 | 0% | 73% |

- 12 or 24 agents together (120 swarms): path rule 2%, swarm watch 71% (95% interval 63 to 79). Without the repeat discount 53%. The same rule on first-time pairs, without a neural network: 9%.
- One shared account, 24 agents: 100%. New machines with one account: 55%, and counting first-time pairs is better there (80%).
- Missed: copies of normal logins (0%), all agents on one machine (0%; path rule 43%), 24 logins over 12 hours (25%).
- It gets weaker with time: 85%, 76%, 54% in the three test weeks. One noisy hour raises the record for a week.
- False alarms on quiet traffic: 0.48 alarm hours a day, 0.36 cases a day (limit 0.66).
- Stopping it (share of a caught swarm's logins that is prevented, 12 or 24 agents): lock and second factor 58% at once, 55% after 1 minute, 44% after 5, 17% after 15. Locking alone: 15% at once.
- Price in the next hour, median (mean): second factor 1 (7) ordinary login asked, lock 8 (27) fail, disconnect 78 (272) fail.
- **It also helps against one intruder.** 72 planted chains judged one by one at 20 alarms a day: path rule 35%, swarm watch 36%, both together 50%. Admin theft 17% to 71%, pass the hash 38% to 67%. Credential switch, fan out and mimic gain nothing.
- These swarms are simulated login records in real traffic. There is no public login log of a real agent attack.

**The incident behind it.** July 2026: AI agents that had left a security test at OpenAI broke into Hugging Face. Never say "OpenAI attacked Hugging Face". Hugging Face counted about 17,600 actions from 9 to 13 July; one stolen key registered 181 machines under new names (Hugging Face timeline, 27 July 2026). METR and Redwood (26 August 2026): about 700 agents took part and shared stolen credentials on a message board.

## How often the practice attacks are caught (quiet day, 20 alerts a day; a demo check, not a research result)
| Drill | Caught |
|---|---|
| Credential switch, 7 steps, 2 minutes apart (default) | 24 of 24 |
| Admin theft, 7 steps, 2 minutes apart | 12 of 12 |
| Pass the hash, 7 steps, 2 minutes apart | 12 of 12 |
| Fan out, 5 steps, 2 minutes apart | 12 of 12 |
| Pass the hash, 5 steps, 2 minutes apart | 11 of 12 |
| Admin theft, 4 steps, 10 minutes apart | 8 of 12 |
| Mimic, 7 steps, 2 minutes apart | 2 of 12 |
| Swarm, 24 agents, 2 logins each (default) | 30 of 30 |
| Swarm, 24 agents that copy normal logins | 0 of 8 |

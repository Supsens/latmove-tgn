# PLAN: Phase II Review I (2 to 5 January 2027)

**Team 05** · Temporal Graph Neural Network for Detecting Multi-Stage Lateral Movement and Generalizing to Unseen Network Attacks
**Guide:** Ms. Ch. Divya · **Started:** 1 January 2027

This folder is self-contained. Nothing outside it was changed.
A box is ticked only after the output exists and has been checked.

## Why a fresh start

The earlier work scored well on a hand-picked sample (average precision about 0.73) but fell to 0.02 to 0.07
when every login was put back, and raised about 200,000 alerts. The cause was the setup, not only the model:

| Old setup | New setup (TRAIL) |
|---|---|
| Trained on a sample enriched with attacks | Trained on the full login stream, before the attack starts, with no attack labels |
| Cutoff chosen on sampled data | Operator sets a daily alert budget and the system calibrates itself |
| Only host memory | Host memory and user (credential) memory |
| Paths built only from alerts, so one missed hop breaks the path | Paths score all hops together, so strong hops can pull in weak ones |
| One main dataset | Three or more datasets, each answering a different question |

## Architecture: TRAIL (Temporal Risk Aggregation for Identifying Lateral movement)

1. **Ingest and graph builder**: logs become hosts (nodes) and time-stamped logins or flows (edges).
2. **Temporal memory encoder (TGN)**: each host and user has a memory vector updated after every event.
3. **Surprise heads**: the model guesses who logs in where and how; a bad guess means a surprising event.
4. **Budget calibrator**: turns surprise into a p-value using only past scores, to meet an alerts/day budget.
5. **Path linker**: joins events in time order across hosts and scores whole paths.
6. **Explainer**: says in plain words which part was unusual.
7. **Analyst console**: the working prototype.

## Datasets

| Dataset | Type | Question it answers |
|---|---|---|
| LANL (from our Kaggle upload, full 73 GB log) | Real enterprise, real red team | Does it work on a real, complete login stream? |
| NF-UNSW-NB15-v3 and NF-CICIDS2018-v3 | Network flows with named attack families | Does it detect attack families never seen in training? |
| AuthChain (our simulator, already in the repo) | Simulated logins with known full paths | Can it rebuild the whole attack path? |

## Rules fixed before looking at any result

- LANL: fit on the hours before the first red-team event. Use days 2 to 7 for design choices. Days 8 to 29 are the final test, run once with the design frozen.
- Every model sees the same events in the same order. Same-second events never see each other.
- Report results that go against us as well. No number goes in the paper or slides without a file in `results/` behind it.
- Publication status is stated truthfully: nothing is "submitted" until the authors submit it.

## Checklist

### A. Setup
- [x] Read the circular, the abstract and the existing repository
- [x] Create this folder and plan
- [x] Extract every remote login from full LANL on Kaggle
- [x] Extract the two NetFlow datasets on Kaggle
- [x] Related work, references and venue list checked (`research/`)

### B. Experiments
- [x] TRAIL model and training code
- [x] Baselines: rarity counts, Isolation Forest, XGBoost, static graph model, plain TGN
- [x] Design choices on LANL days 2 to 7, then freeze
- [x] Final LANL run, two seeds
- [x] Unseen attack families on NetFlow data
- [x] Path reconstruction on LANL-Chains (replaces AuthChain, whose normal traffic had no habits)
- [x] Ablations (remove one part at a time)

### C. Prototype
- [x] Live console backed by the trained model
- [x] One-click start on this laptop, works offline
- [x] Tested end to end, real screenshots saved

### D. Review deliverables (circular)
- [x] System design diagrams, with why each one is needed
- [x] Module identification and description
- [x] Implementation screenshots and live demo script
- [x] Work status and future plan
- [x] Publication status
- [x] Conclusion
- [x] Presentation (PPTX and PDF)

### E. Documents
- [x] From-scratch explainer PDF, with viva questions and answers (54 pages; chapter 5 explains both promises of the title)
- [x] Easy guide (one idea a page) and speaker notes for each of the four speakers
- [x] Phone page with the first speaker's words, all slides and the easy guide (`phone/index.html`)
- [x] IEEE-format paper (LaTeX and PDF)
- [x] Final check of every deliverable against the circular

### F. Only the team can do these
- [ ] Get the project logbook signed by the guide
- [ ] Formal dress; practise the demo once on the presenting laptop
- [ ] Approve the author list, choose the venue and submit the paper

## Log

| Date | What happened |
|---|---|
| 1 Jan 2027 | Folder created. LANL raw log found on our Kaggle account, so extraction runs there. |
- 1 Jan: UNSW finished (3 seeds). TRAIL leads label-free methods on known routes (0.730), but not on original addresses (0.563 vs 0.998 for plain TGN). XGBoost with labels is better in all 9 families. All three go into every document.
- 1 Jan: LANL is processed on Kaggle only; just small result files come to the laptop.
- 1 Jan, 09:30, written BEFORE any CICIDS2018 model result was seen: on UNSW the size view alone ranks best (average precision 0.876 against 0.730 for the three-view average; destination view at chance). This was found with test labels, so it is not claimed as a result. Prediction to check on CICIDS2018: the size view alone beats the three-view average on known routes.
- 1 Jan, 09:45: found a bug: on a CPU, the saved model memory was not a real copy, so the first attack-chain run and demo files had seen later events. Those outputs were discarded, the code fixed, a CPU test added, and the job rerun. The main LANL analysis and UNSW do not use saved memory and are not affected.
- 1 Jan, between 09:44 and 09:48, design change made on development days only (2 to 7). Finding: with a budget of 20 alarms a day the first design raised about 3,300 a day, because busy machines repeat the same odd behaviour and the evidence multiplies. Fix: repeat discount, p' = min(1, p x (1 + r)), r = decayed count of equally odd earlier events by the same machine (destination, manner) or account (source). p' is never below p, so the bound's proof is unchanged.
  Selection rule, fixed before running: among settings whose real alarm rate on days 2 to 7 is at most 2 x the budget at 5, 20 and 50 alarms a day, take the one with the highest mean share of red-team logins inside cases. If none qualifies, take the one with the smallest mean log excess over budget. No evidence-flow result of days 8 to 29 had been looked at when this was written. Event rankings of days 8 to 29 (sum, source, destination, manner) had been seen.
- 1 Jan, before 09:48, added before the run: second guard, own history. p' = max(p, 1 / (n0 + m)) x (1 + r), m = decayed number of events of that machine or account, n0 in {off, 100000, 10000}. Half-life of the counts 1 or 3 days. Same selection rule.
- 1 Jan, 09:49 (before any run of the new design): rule tightened. Coverage counts red-team logins on the trails of alarms, not inside cases, because a very large case would cover them trivially.
- 1 Jan, 10:35: new alarm design on real LANL. Days 2 to 7: 9.7 alarms a day for a budget of 20 (first design: about 3,300), but none of the 34 red-team rows is on an alarm trail; only 8 of 144 settings met the limit, all with coverage 0. Planted attacks (days 9 to 11, 50 a day): TRAIL recovers 42% of hops, "alert, then link" 14%.
- Daily review list (top 10 machines, days 8 to 29): seed 0 covers 82% of red-team logins, seed 1 covers 0%. Both are reported; 82% alone must not be quoted. The console now shows this list, because the alarm rule misses the real red team in the demo replay.
- 1 Jan, 10:45, outcome of the 09:30 prediction (CICIDS2018, one run): size view alone 0.188, three-view average 0.174. It held, but narrowly. The best single view is service (0.340), which was not predicted; it also beats plain TGN (0.282).
- Final LANL days 8 to 29, seed 1: alarms a day 2.9 / 4.7 / 7.2 / 10.9 for budgets 5 / 20 / 50 / 100, so the budget holds. Only 7 of 530 red-team rows are in cases at 20 a day. Design stays frozen; no change after this.
- 1 Jan, 11:15: two more CICIDS2018 runs started (original addresses, seed 0; known routes, seed 1). Whatever they show will be reported; known-route numbers become the mean of both seeds.
- 1 Jan, 11:38, final LANL (days 8 to 29, two TRAIL runs): 5.5 alarms a day for a budget of 20; 1.2% of red-team rows in cases. Without the repeat discount: 45 alarms a day and 43%. Checking 10 machines a day: TRAIL 31% in both runs, every other method 0%. Average precision: TRAIL sum 1.3e-3, pair rarity 9.3e-4, TRAIL e-value 4.4e-4, plain TGN 1.7e-5. Design unchanged.
- 1 Jan, 11:45: checked against the circular. Diagrams: slides 4 to 10. Modules: 11 and 12. Implementation: 14 and 15, plus the live demo. Work status: 19. Future plan: 20. Publication: 21. Conclusion: 22. Still running: the two extra CICIDS2018 runs (original addresses; second seed). The explainer shows PENDING for the first one.
- 1 Jan, 12:05: both extra CICIDS2018 runs finished and added. Known routes, second seed: plain TGN 0.411, TRAIL 0.213, so the loss is confirmed (two-run means 0.347 and 0.194). Original addresses, one run: plain TGN 0.259, TRAIL 0.105 (AUC 0.51, no better than chance), pair rarity 0.063. Every planned run is now reported.
- 1 Jan, 12:20: base paper named in our literature review (paper 17, Duan et al., IEEE TIFS 2024) added to the explainer (questions 41 to 43), backup slides 23 and 25, and the paper (31 references, still 6 pages).
- 1 Jan, 12:55: prototype rebuilt as a usable product. New interface (Overview, Cases, Machines, Data sources, Settings), import of real log formats, live logins through a collector, saved decisions, expected activity, reports, drills on imported networks. 17 product tests and 25 model tests pass. Learning and checking now use the same block size for imported networks, so live and imported logins get identical scores. The model and the research results are unchanged.
- PicoDomain (real red team, 446 logins checked): no case at 20 alerts a day. With an earlier, inconsistent block setting a case had opened; that result is not used. HR-WIN7-2 and RND-WIN10-2 stay among the three strangest machines in all four settings tried.
- Explainer: new chapter "The prototype: run it and explain it" with screenshots, what to say per screen, the 6 minute script and likely questions.
- 1 Jan, 14:45 to 15:04, new question: agent swarms (motivated by the July 2026 Hugging Face intrusion). Development days only. Finding: the same 24 logins are caught in 100% of cases from 1 or 2 agents and in 0% from 12 or 24 agents, with both models, because no path of three logins exists. A second level was designed on days 3 to 7.
  Tried on development days: 5 ways of counting x 6 windows x 7 cuts x 2 scores (with and without repeat discount), pairs and triples of them, 5 combined statistics, last 72 hours against most similar hours.
  **Frozen rule (written 15:04, before any swarm result of days 8 to 29 was seen).** Joint p-value of a login = Fisher's method on the three discounted p-values. Counter 1 (scattered): most logins within 30 minutes with joint p <= 24/N (one an hour by chance) whose machines and accounts are all different. Counter 2 (shared key): most machines within 30 minutes from which one account made logins with joint p <= 240/N (ten an hour). Alarm = a counter beats its highest hourly peak in the 72 hours, among the last 168, whose number of logins is closest to the current hour. Bound if hours are exchangeable: 48/73 = 0.66 false alarms a day. N = logins of the day before. The case stays open for 30 minutes after its last alarm.
  Test, run once per model: days 8 to 29, 27 cells x 30 swarms = 810 swarms, planting seed 2027, every swarm judged alone. Caught = an alarm in which at least half of the counted logins belong to the swarm. Path layer unchanged, at 20 and 50 a day. Also run: the same rule without the repeat discount, and the same rule on a counter of first-time (account, machine) pairs without any neural network. Response: lock counted accounts, isolate their machines, or ask for a second factor on logins with joint p <= 240/N for two hours; delays 0, 1, 5, 15 minutes.
  Expected before the run: mimic 0%; swarms spread over 12 hours mostly missed; all agents on one machine mostly missed; the real red team (one machine, many accounts) is not a swarm in this sense and will probably not be found.
- 1 Jan, 15:57, final swarm runs (both models, run once): 12 or 24 agents: path rule 2%, swarm watch 71%. Copies and agents on one machine 0%, as expected. 24 logins over 12 hours 25%. 85% in the first test week, 54% in the last. Quiet traffic 0.48 alarm hours a day against a limit of 0.66. Counting first-time pairs is better in one setting (new machines with one account, 80% against 55%); reported.
- 1 Jan, 15:56 to 16:10: the 72 planted chains judged one by one by both rules. Path rule 35%, swarm watch 36%, both together 50% at 20 alarms a day. Nothing was changed after the swarm runs; only this question was new.
- 1 Jan, prototype: swarm drills, swarm cases, measures to stop an attack with their price, script for a Windows domain. Found while testing: a second drill was hidden by the first, because the first had raised the weekly record. Drills and confirmed attacks no longer enter the record (`known` in `swarm.py`; the experiments do not use it). Default drill is now the credential switch (24 of 24 caught), and every drill plays in about 20 seconds.
- 1 Jan, documents: paper now has both rules (6 pages), explainer has chapter 10 on swarms (65 pages, 47 questions), slides 19 and 20 are new, and six diagrams show the second rule. Work status is slide 21, future plan 22, publication 23, conclusion 24.
- 1 Jan, evening: the review deck now shows 15 slides, and 10 more are hidden for questions (16 to 25). Four speakers: Supriyo 1 to 3 and 13 to 15, Bala Rohith 4 to 7, Pranava Sri 8 to 10, Deepak 11 and 12. Circular: diagrams 3 to 8, modules 9, implementation and demo 11, work status and future plan 14, publication status and conclusion 15. New: a short easy guide and one PDF of speaker notes for each person. The slide numbers in the entries above are from the earlier, longer deck.

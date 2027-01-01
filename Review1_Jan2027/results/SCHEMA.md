# results/summary.json (written by the experiment code; every document reads its numbers from here)
Any key may be missing until its run finishes: show "PENDING".
- netflow.{unsw|cicids2018}.{known_route|raw}: list of {method, seeds, ap, ap_sd, auc, recall1, macro1, macro1_sd, fpr1, f1, family:{name:recall}}  (suffix 1 = threshold set for 1% false positives on benign calibration flows; macro1 = mean recall over families)
- netflow.{..}.xgb: list of {family, metric:'ap', seen, unseen, trail, seen_recall, unseen_recall, xgb_fpr}. seen/unseen/trail are AVERAGE PRECISION on the same test flows (family + all harmless). netflow.{..}.xgb_fpr = mean real false-positive rate of XGBoost at a 1% target.
- lanl.events: list of {method, seeds, ap_all, auc_all, ap_final, auc_final}  (fractions, not percent; _all = hour 41 to last scored day (see lanl.census), _final = days 8-29)
- lanl.published: list of {method, ap_all, source}  (same protocol, from Larroche 2026)
- lanl.host_days: list of {method, budget, found, total, covered}  (review `budget` source hosts per day; covered = share of red-team logins uncovered)
- lanl.budget and lanl.budget_no_flow (same events, evidence never moves): list of {requested, alarms_per_day, cases_per_day, true_alarms, true_cases, cases, precision, case_precision, red_covered, case_steps_median, case_steps_max, first_delay_s}. red_covered = share of red-team login rows inside cases
- lanl.ablation: at a budget of 20 a day, list of {variant, + the lanl.budget fields}
- lanl.view_ap: list like lanl.events, one per surprise view.  lanl.census, lanl.chosen, lanl.calibration
- chains.by_strategy: list of {strategy, campaigns, detected, hops_recovered, exact}   chains.methods: list of {method, detected, hops_recovered, exact, cases, true_cases, step_precision, median_delay_s}   chains.budget, chains.campaigns, chains.per_budget
- speed: {events_per_second_gpu, events_per_second_cpu, parameters}

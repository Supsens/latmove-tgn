# Continuous LANL evaluation protocol

Dated 12 December 2026. This is a local design record for the follow-up, written before generating its scores. It is neither a registration nor evidence of independence. We already know the performance on enriched samples and seven selected prefixes. The project inspected this release before the follow-up. The comparison addresses a mechanism within one exercise.

## Question and estimand

For a fixed set of scored logins, how much does restoring omitted events to the host histories change average precision? When every recorded login competes for attention, what difference does it make to restore history at training time as well? Are differences in workload due to the learned ranking or to the population used to set the validation cutoff? All differences are paired within model seed. The primary endpoint is noninterpolated average precision for the 50 known test annotations among all test LogOn rows. Higher AP for models fitted with intact histories is a hypothesis. Record all three fits and the sign of each paired difference regardless of outcome.

## Cohort and time

Use the [LANL release](https://csr.lanl.gov/data/cyber1/) and SHA-256 digests from the archived v3 manifest. Use LogOn ordinals starting at zero, ordered as published. Use times in seconds since the release origin. Intervals are half open. Train on days 0–13, set cutoffs on days 14–20 and evaluate on days 21–29. Carry memory continuously without daily resets, including through the two boundaries. Treat the last 28 days as outside this study. This fixed horizon includes every annotated second, as known from the archive. It avoids letting a tagged event determine the end of a shift. Retain the full logged population including self-loops and failed attempts and also report the remote-only test ranking. Published omissions and clock granularity still apply.

Cross-check the expected census counts 101,469,323 / 47,686,891 / 66,599,593 against the downloaded data. Audit 749 red-team rows, 715 distinct keys and the 700 retained unambiguous matches using second, source account and directed host pair. The one ambiguous key has two possible logins. Keep both in the history and the score universe without granting either a unique tag. Record their split. Report a sensitivity excluding these rows if they are in test. All unmatched events have unknown incident status. No tag field or user name enters a neural score.

## Arms and comparisons

* A. Use the existing authentication-only fits and the continuous sampled score ledger on the enriched test set.
* B. Replay the same checkpoints on every LogOn, scoring the same sampled ordinals as in A. A → B changes only history.
* C. Rank the entire test population with the scores from B. B → C changes only the ranking denominator and competitors. For a given checkpoint and threshold all shared scores and tagged decisions must remain identical.
* D. Fit again with every observed login updating history. Only the original 100,598 retained training targets contribute to the supervised loss. These same targets, training vocabulary, seeds 42–44, optimizer, loss, width, epoch count and minibatch order also produced A. Score all events as in C. C → D tests access to representative histories during fitting. Also score the sampled evaluation ordinals using D.
* Additional input comparison. If the original flows can be verified, repeat C and D for the paired joint models, joining completed directed traffic in the previous 1,800 seconds as in the paired study. Check prepared matches against recomputed raw inputs. Separate this coverage analysis from the primary authentication endpoint.
* Training-derived controls. Score a binary lookup of previously tagged source hosts, and separately the current authentication signature shared by every training tag. Neither is evidence of a novel source or incident. Compare with a supervised boosted tree receiving current features and summaries of the same four earlier messages at each endpoint. Keep feature access, number of training targets and test population explicit.

## Decisions and measurement

Keep the original sampled validation cutoff for the frozen models. For all learned models additionally apply a threshold determined from full, preceding validation scores alone at a target of 1,000 alerts per million rows. The cutoff is the last admitted score if its entire tie group fits. Otherwise exclude that tie. Report achieved validation and test counts. Do not adjust thresholds on test. For D also measure the cutoff derived from the matched validation targets alone. Describe event F1 and FPR against tags, unmatched workload, time from first test tag to first detected tag, and retrospective rank retrieval. Recall and delay concern the tags only. Do not impute path labels or negative incident adjudication from LANL. Keep family experiments separate.

Report full-day counts and per-seed results. Repeated seeds are algorithmic sensitivity, not independent campaigns. Show day-deletion sensitivity for the ranking comparison. Do not assign independent precision to all event rows. All steps must be checkable using compact rank ledgers, input digests and previously held-out scoring code. Check the efficient implementation against the reference encoder on real and constructed inputs, including split boundaries, missing messages and ties. Disclose changes to this design in the report.


# Learn Tracepoint in one week

Get the printable [Week 1 workbook](study-material/Tracepoint-Week-1.pdf) and [optional Week 2 workbook](study-material/Tracepoint-Week-2.pdf). Each day starts with a YouTube clip. Stop at the listed time and use any spare minutes to pause, replay or take notes. Use Ctrl+F in a source file to jump to a named function. You can begin with a browser and paper.

## Week 1 · Understand and demonstrate the whole project · 9 hours

Start here even if you have never programmed. Work Monday–Friday for 60 minutes each and Saturday–Sunday for 120 minutes each. Keep one page of notes per day. You can stop after Sunday with a worked example, a checked result and a short defense. Week 2 uses another nine hours to trace the implementation more closely.

### Monday · Read a program and its first result · 60 minutes

- **18 min — Watch on YouTube.** [CS50 on giving Python a command](https://www.youtube.com/watch?v=JP7ITIXGpHk&t=199s) (03:19–10:00) and [Corey Schafer on reading a CSV](https://www.youtube.com/watch?v=q5uM4VKywbA) (00:00–08:00). Pause and point to one command and one row of data.

- **8 min — Choose your desk.** With the source folder, open PowerShell there. On the project's configured Windows machine, the [source launcher](Start-Tracepoint.cmd) starts the workstation. On GitHub, use **Download raw file** on the Windows prototype ZIP to get just this kit. On another Windows x64 machine, extract the entire [journal kit](delivery/journal/Tracepoint-Journal-Windows.zip) to a writable folder and open `OPEN-TRACEPOINT.cmd`. For the lightest route, open the [standalone HTML viewer](delivery/journal/Tracepoint-Paths.html) in a browser. If GitHub shows its source code, choose **Download raw file**, save the `.html` file, then double-click it. Use the linked source files as reading material alongside either demo. The viewer alone suffices for the study exercises. The import exercise has a paper alternative.
- **10 min — Learn four words.** A folder groups files. A command line takes a typed instruction. Python is a language for giving a computer instructions. A CSV is a table saved as plain text with commas between columns. Try `Get-Location`, then `Get-Content research/journal_replication/results/blocks.csv -TotalCount 4`. Alternatively open the [same CSV](research/journal_replication/results/blocks.csv) in a text editor. The header names the columns. The next three lines describe three ways of ranking the same first block of transactions.
- **15 min — Follow a tiny Python function.** Open [run.py](research/journal_replication/run.py) and find `def index(batch, block, size)`. A function gives a calculation a name, the three inputs sit in parentheses, and `return` gives back the result. Trace `index(1, 2, 3)` as `1 * 3 + 2`. If Python is installed, type `python -c "print(1 * 3 + 2)"` in PowerShell. Otherwise do the same calculation on paper. It converts a block number within a batch into a number across batches.
- **9 min — Check.** Your calculation gives 5. Read the first native row out loud using column names. For block 0 it reports 32 reference transactions, five reviews and one exact hit. Explain why running three methods on the block still gives 32 distinct references.

### Tuesday · Turn sign-ins into a graph with a clock · 60 minutes

- **18 min — Watch on YouTube.** [Stanford CS224W on why graphs are useful](https://www.youtube.com/watch?v=JAB_plj2rbA) (whole, 11:54), then [MIT on graphs](https://www.youtube.com/watch?v=s-CYnVz-uh4) (00:00–05:00). Draw two dots and an arrow. Say what each will mean in a sign-in record.

- **10 min — Draw it.** A host is a computer. Authentication means checking an identity. A principal is the account or service signing in. A log is the list of recorded events. A sign-in from A to B makes a directed edge A → B between two nodes. Draw A → B at 10 seconds, B → C at 12, and D → B at 11. Both arrivals at B could precede B → C. Seeing compatible hosts and times gives a candidate explanation.
- **12 min — Inspect.** Read [assign_split and group_atomic_batches](src/latmove_tgn/data/splits.py). A feature is a measurement calculated from the data. Train means learn from early data, validation means choose settings on later data, and test means measure the frozen choice on subsequent data. Events with equal timestamps form one group. Read [calculate_features](src/latmove_tgn/features/causal_features.py) and look for a count or elapsed-time feature.
- **12 min — Trace by hand.** Cover the two later arrows. Write down what information exists when the first arrow arrives. Uncover the rest in time order. Now make both arrivals occur at 10 and score both from the same prior state before adding either. Counting a later observation while scoring an earlier one leaks an answer from the future.
- **8 min — Check against a case.** The [case walkthrough](START-HERE.md) identifies two eligible preceding observations for 13438830 and none for 12428700. Explain how your three arrows illustrate the first case and what evidence would identify the correct pair.

### Wednesday · Understand the detectors and their scores · 60 minutes

- **20 min — Watch on YouTube.** [StatQuest on how a model learns](https://www.youtube.com/watch?v=Gv9_4yMHFhI) (whole, 12:45) and [Emanuele Rossi introducing temporal graph networks](https://www.youtube.com/watch?v=W1GvX2ZcUmY) (00:00–06:00). Write what can change when the same host signs in again.

- **9 min — Build intuition.** Pair rarity asks how often a host pair appeared. A detector flags an event that deserves a closer look. A tree branches on features such as historical counts. A GRU keeps a learned summary of a sequence. GraphSAGE combines nearby nodes' information. A temporal graph network (TGN) combines graph neighbors with event timing and can update each host's memory. A score lets us sort events for review.
- **14 min — Trace two different jobs.** Open `TemporalNet.forward` in the [journal’s sign-in detector](results_final_delivery/supervised_temporal_shadow/network.py). It gathers earlier events at each endpoint and gives the current sign-in a score. Now open `features` and `probabilities` in the [fitted pair ranker](scripts/observed_path_fit.py). This model combines seven measurements to score whether **two** events belong together. Training learns weights from past examples. Inference uses those saved weights on a new example. Draw one box for each model and label what one score represents.
- **10 min — Work an example.** Label Tuesday's A → B and B → C with the same known user, D → B with a different user. For each possible pair, write the gap and whether the known users match. Find the corresponding names in `FEATURES`. Identify one extra input the model needs before you could reproduce its score.
- **7 min — Check.** The gaps are two seconds and one second. Shortest-gap ranking favors D → B, whereas user agreement favors A → B. Read `rank_arm` in the [replay code](scripts/observed_auth_replay.py) and say which column supplies the calibrated order. Answer: `model_score`, highest first.

### Thursday · Measure what a reviewer gets · 60 minutes

- **15 min — Watch on YouTube.** [StatQuest on the confusion matrix](https://www.youtube.com/watch?v=Kdsp6soqA7o) (whole, 07:12) and [its precision and recall recap](https://www.youtube.com/watch?v=PWvfrTgaPBI) (whole, 00:42). Replay the recap, then draw the two different denominators from memory.

- **10 min — Count first.** Imagine three true events in a log. If you review the first five suggested events and find two, precision is 2/5 (the fraction of reviews that hit), recall is 2/3 (the fraction of all true events found). Average precision (AP) summarizes a ranking across cutoffs. With true items at ranks 1 and 3 and no others, AP is the mean of 1/1 and 2/3, about 0.83.
- **10 min — Inspect the implementation.** Find `compute_event_metrics` in [event_metrics.py](src/latmove_tgn/evaluation/event_metrics.py) and `select_threshold_for_alert_budget` in [thresholds.py](src/latmove_tgn/evaluation/thresholds.py). A threshold turns scores into alerts. Select it on validation, then keep it fixed on test. An annotation is a reference label. An unmatched LANL observation can lack a label.
- **17 min — Calculate an actual result.** Open the [journal comparison](research/journal_replication/results/comparison.csv). Use the primary-routes, primary-pace rows. The calibrated queue has 27 exact hits, native continuity 13, each with 60 reviews and 384 reference transactions. Compute each queue's precision and recall.
- **8 min — Check.** You should get 45% and about 7.0% for calibrated, 21.7% and about 3.4% for native. Explain how 45% of reviews can be correct while most transactions are missed. An exact hit must match both recorded event IDs.

### Friday · Audit the experiment and its limits · 60 minutes

- **18 min — Watch on YouTube.** [StatQuest on holding data out](https://www.youtube.com/watch?v=fSytzGwwBVw) (whole, 06:04) and [OpenInfra Foundation on a distributed trace](https://www.youtube.com/watch?v=yM2BiSo45M0) (00:00–09:00). Sketch an earlier training period and a later test period. Tracepoint keeps time order when it tests a detector.

- **9 min — Identify the controls.** Read the design in [protocol.json](research/journal_replication/protocol.json) and `run` in the [runner](research/journal_replication/run.py). Two route sets crossed with two traffic cadences give four conditions. Frozen weights, matched blocks and five reviews per block make the methods comparable. The design records these choices before measurement.
- **10 min — Trace the boundary.** Find `score` and `evaluate` in [observed_auth_replay.py](scripts/observed_auth_replay.py). A passive observation records what the reviewer can see. A separate completion receipt links the two events belonging to one controlled transaction. The scorer seals its output before evaluation sees the receipts.
- **15 min — Audit the headline.** In the [12-row table](research/journal_replication/results/comparison.csv), sum hits across the four conditions separately for calibrated and native. Sum references and reviews for just one arm. Here, *native* means the earlier model using recorded time precision, and *calibrated* means the fitted pair ranker. Compare the abstract in the [paper source](paper/journal-integrated/main.tex).
- **8 min — Check.** You should get 91 versus 40 exact hits for 240 reviews of 1,536 reference transactions per method. A review budget is how many suggestions a reviewer is allowed to inspect. The service workload was controlled and benign. In two independent Alibaba production-call samples the fitted model recovered 0 direct links in 50 reviews each, while shortest gap recovered 41 and 32. Explain which dataset has transaction receipts, which has call parentage and which has individual enterprise sign-in tags (LANL). None of these labels alone establishes an attacker's first access.

### Saturday · Give a working prototype demonstration · 120 minutes

- **25 min — Watch on YouTube.** [Corey Schafer on reading JSON](https://www.youtube.com/watch?v=9N6a-VLBa2I) (00:00–10:00) and [CS50 on querying stored records](https://www.youtube.com/watch?v=vHYeChEf2lA) (00:00–12:00). JSON stores named values. Write a toy record with a time, a source and a destination.

- **14 min — Start the demo.** Use Monday's environment choice. In the workstation choose **Inspect verified paths**, or open the [standalone viewer](delivery/journal/Tracepoint-Paths.html). Pick a transaction and copy the two event IDs, method name, review budget and whether the pair reached the queue. Switch method and describe what changed on the screen.
- **20 min — Investigate an archived alert.** In the workstation's Alert inbox search 13438830, then 12428700. In viewer-only mode use the [illustrated workbench guide](docs/phase2/mentor-workbench.md) and [case notes](START-HERE.md). Record the trigger, predecessor count and source for each. Write a one-sentence analyst note separating what was observed from what you infer.
- **25 min — Follow scoring.** Read the guide's import section and [StreamEngine.ingest_batch](src/latmove_tgn/streaming/engine.py). In a fresh practice workspace on the configured source machine you can launch `.\Start-Tracepoint.cmd --port 8031 --db .build/student-practice/ops.sqlite` (choose a new database name if used before). Choose **Import log → Preview five-record example → Import 5 records** and repeat. For a read-only exercise trace the documented example on paper. Distinguish preview, scoring, an observation saved to the journal and an alert opened for review.
- **20 min — Inspect a scoring decision.** In [rank_arm](scripts/observed_auth_replay.py) find the set of routes already seen. Take three toy candidate scores: 0.9 and 0.8 for route A–B–C, 0.7 for D–B–C. With two slots and one representative per route, circle the selected candidates. Compare this policy with keeping all occurrences.
- **16 min — Demonstrate and check.** Narrate the two-case comparison without notes, show one exact-pair example, and explain the five-record outcome. Expected in fresh practice: five new observations, zero new alerts and no duplicate additions on repeat. Expected toy scores: 0.9 and 0.7. The archived alerts and the controlled transaction viewer answer different review questions.

### Sunday · Verify the evidence and defend the paper · 120 minutes

- **30 min — Watch on YouTube.** [Computerphile on file hashes](https://www.youtube.com/watch?v=DMtFhACPnTY) (whole, 10:21) and [MIT’s Patrick Winston on how to speak](https://www.youtube.com/watch?v=Unzc731iCUY) (00:00–15:00). A hash helps check that saved bytes match. Write the first two sentences of your own talk.

- **17 min — Read strategically.** Open the [journal PDF](delivery/journal/Tracepoint-Journal-Paper.pdf). Use the printed pages as a guide: event model 2, family holdouts 4, queue 5, controlled transactions 6, enterprise replay 8, replication and transfer 9, workstation 11, discussion 14, conclusion 15. Read the abstract and limitations, then trace one table row back to Friday's CSV. Make three cards headed “event”, “candidate pair” and “exact reference pair”. Put one real project example on each.
- **24 min — Independently check the receipt accounting.** With Python available, run the following from the source root. It reads saved evidence and requires only the standard library. Without Python, read the assertions in [verify_recording](research/journal_replication/verify_recording.py) and manually match block 0 against its three rows in [blocks.csv](research/journal_replication/results/blocks.csv). Label your notes “manual block check” or “full verifier run” as appropriate.

  ```powershell
  python -m research.journal_replication.verify_recording research/journal_replication/recording.zip research/journal_replication/results
  ```

- **22 min — Assemble a five-minute viva.** Spend one minute each on the question, the graph/time model, the sealed experiment, the prototype, and a failure. Use the LANL abstract result: the supervised graph retrieved 34 of 50 tagged sign-ins in 246 reviews. Across seven unthinned prefixes only ten of 50 had an eligible predecessor. Explain why event tags cannot certify causal predecessor links.
- **15 min — Practice under questioning.** Answer “Why hold out future time?”, “How can a better ranker still miss most transactions?”, “Which fair baseline challenges your result?” and “What would you measure at a new site?” Point to one function, one numerical comparison and one observed case without reading a script.
- **12 min — Pass check.** The full verifier reports 16 manifests, 48 blocks, 1,536 receipt-linked transactions and 144 five-review queues. The manual check gives one exact hit for each method in block 0. Repeat the headline including denominators, show the counterexample from Alibaba, and give the narrower conclusion that the fitted ranker improved exact recovery on the controlled workload.

## Optional Week 2 · Follow the code and diagnose failures · 9 hours

### Monday · Parse and split data · 60 minutes

- **18 min — Watch on YouTube.** [Corey Schafer reading CSV rows](https://www.youtube.com/watch?v=q5uM4VKywbA) (whole, 16:11). Copy a header and underline the values you would need to recognize a particular sign-in.

- **11 min** — Read [the LANL parser](src/latmove_tgn/data/lanl_parser.py) and [label join](src/latmove_tgn/data/labels.py). List the fields identifying one labeled sign-in.
- **13 min** — Trace [assign_split and group_atomic_batches](src/latmove_tgn/data/splits.py) on three toy records at times 10, 10 and 11. Use the code's comparison operators to explain which side includes a cutoff timestamp.
- **10 min** — Look at the first block of [saved measurements](research/journal_replication/results/blocks.csv). Mark observation fields in your toy records versus evaluation fields in this table.
- **8 min** — Teach back why the three toy events make two time groups and why a block's hit count could never be a legitimate scoring input.

### Tuesday · Understand training without a training run · 60 minutes

- **20 min — Watch on YouTube.** [3Blue1Brown on gradient descent](https://www.youtube.com/watch?v=IHZwWFHWa-w) (00:00–12:00) and [Rossi on temporal graph networks](https://www.youtube.com/watch?v=W1GvX2ZcUmY&t=360s) (06:00–13:00). Write one sentence each about what training changes and what information memory carries forward.

- **10 min** — Sketch [TemporalNegativeSampler](src/latmove_tgn/training/negative_sampling.py) and [train_self_supervised](src/latmove_tgn/training/trainer.py). A sampled alternative edge gives training a contrast with an observed interaction. It carries no incident verdict.
- **12 min** — Follow one batch through score, loss (a number measuring prediction error), and parameter update. In [TGN](third_party/tgn/model/tgn.py), locate the use of memory and time encoding. Write the inputs and outputs in ordinary words.
- **10 min** — Find `tgn` and `tgn_no_edge_features` at the same review budget in the journal’s [five-seed ablation table](paper/journal-integrated/evidence/historical/canonical-summary.csv). An ablation removes one ingredient and repeats the comparison. A seed fixes the starting point for one training run.
- **8 min** — In the `average_precision_mean` column, the base model gives about 0.00140 and the version without edge features gives about 0.01852. Explain why matching data and seeds matters, and why mean AP is a different question from Friday’s number of correct two-event reviews.

### Wednesday · Trace one fitted pair · 60 minutes

- **17 min — Watch on YouTube.** [StatQuest on logistic regression](https://www.youtube.com/watch?v=yIYKR4sgzI8) (whole, 08:47), then [Corey Schafer on JSON](https://www.youtube.com/watch?v=9N6a-VLBa2I&t=180s) (03:00–09:00). Draw the S-shaped curve and look for saved numbers in today’s model file.

- **10 min** — Inspect `FEATURES`, `features` and `probabilities` in [observed_path_fit.py](scripts/observed_path_fit.py). Circle the continuity score, gap and intervening activity.
- **14 min** — Open the [saved model](artifacts/observed-edition/path-model.json) beside the probability calculation. Trace how a raw feature is scaled, multiplied by a learned weight and combined with other inputs. A logistic transform maps the combined value into the interval from zero to one.
- **12 min** — Draw a first event at 10, terminal event at 15 and an extra inbound event at 12. Follow `intervening` in the feature code. Move the extra event to 15 and trace again.
- **7 min** — Verify the open interval counts one event at 12 and zero at 15. In the same code, point to the check for a shared relay and positive time gap.

### Thursday · Compare review policies · 60 minutes

- **15 min — Watch on YouTube.** [StatQuest’s confusion matrix](https://www.youtube.com/watch?v=Kdsp6soqA7o) (whole, 07:12) and [precision and recall recap](https://www.youtube.com/watch?v=PWvfrTgaPBI) (whole, 00:42). This time imagine only five reviews are allowed. Draw the five slots and decide what a repeated route costs.

- **10 min** — Read [the review-policy study](research/journal_review_policy/README.md) and `select` in its [evaluator](research/journal_review_policy/evaluate.py). A policy decides how many occurrences of a route may consume scarce review slots.
- **15 min** — Compare all-occurrences and calibrated in the [four-condition table](research/journal_replication/results/comparison.csv). Copy hits, reviews and routes reviewed for primary/primary.
- **12 min** — Draw five review slots and assign repeated occurrences to two routes. Reorder using one slot per route. Explain how a correct occurrence may be lost when another occurrence wins its route.
- **8 min** — Verify 30 versus 27 hits for 60 reviews in that table cell, with 49 versus 60 routes reviewed across its blocks. Explain the tradeoff between covering different routes and preserving repeated instances.

### Friday · Debug a failed check · 60 minutes

- **20 min — Watch on YouTube.** [CS50 on how tests work](https://www.youtube.com/watch?v=tIrcxwLqzjQ&t=24s) (00:24–08:24), then [its pytest chapter](https://www.youtube.com/watch?v=tIrcxwLqzjQ&t=1018s) (16:58–26:58). Write a prediction before looking at a test’s expected answer.

- **8 min** — Open [the study tests](tests/test_observed_auth_study.py). Find `test_shortest_gap_ranking_uses_only_gap_and_stable_id`. A test provides inputs, runs code and asserts an expected result.
- **13 min** — Read that test beside [rank_arm](scripts/observed_auth_replay.py). Predict how equal gaps are ordered before reading the assertion. Sketch a bad implementation that sorts on the model score first, and identify the observation that would reveal the error.
- **13 min** — In the configured Python environment, run `python -m pytest tests/test_observed_auth_study.py -k shortest_gap_ranking_uses_only_gap_and_stable_id -q`. Otherwise compare the fixture to the assertion by hand. When diagnosing a failure, first copy the test name, input and expected versus observed order.
- **6 min** — Check that equal gaps use the stable candidate ID. Explain how an import error differs from a ranking assertion, and record whether you executed or manually traced the test.

### Saturday · Follow a case from input to output · 120 minutes

- **30 min — Watch on YouTube.** [Corey Schafer on Python and SQLite](https://www.youtube.com/watch?v=pd-0G0MigUA) (00:00–16:00) and [CS50 on querying a database](https://www.youtube.com/watch?v=vHYeChEf2lA&t=720s) (12:00–23:00). Draw one saved row for a case. Imagine closing and reopening the app.

- **18 min** — Follow `create_app` in [the Tracepoint launcher and web API](scripts/tracepoint.py), then `create_ops_router` in [the SQLite case journal](scripts/ops_store.py). SQLite stores the case in a local file. Draw what happens when a reviewer saves a note and reloads the case. Find the browser code in [the workstation frontend](demo/ops-console).
- **24 min** — Open `test_case_history_survives_full_app_restart_without_reseeding` in the [Tracepoint integration tests](tests/test_tracepoint_app.py). Trace the review of case `12428700` from its first save to a second app start. Check that its revision becomes 1 and the workspace counts one case in review.
- **28 min** — Follow [block_candidates, rank_arm, score and evaluate](scripts/observed_auth_replay.py). For a transaction in the [viewer](delivery/journal/Tracepoint-Paths.html), identify where a candidate can be absent, lose its route's representative slot or rank below the budget. Write the reason shown for your selected example.
- **20 min** — Walk through both diagrams. Check that one ends with a review or case and the other with a comparison to a held-back reference. Use your transaction's IDs to explain why a plausible route and a matched occurrence are different.

### Sunday · Reconcile results and present independently · 120 minutes

- **30 min — Watch on YouTube.** [OpenInfra Foundation on distributed traces](https://www.youtube.com/watch?v=yM2BiSo45M0) (whole, 16:04) and [MIT’s How to Speak](https://www.youtube.com/watch?v=Unzc731iCUY&t=900s) (15:00–25:00). Pick one trace example and one figure to explain aloud during your defense.

- **20 min** — Read the [external study](research/journal_external/README.md) and [Windows corroboration audit](research/journal_windows_transfer/README.md). Make a table with observation, reference and claim supported for each source.
- **24 min** — Follow [verify_recording](research/journal_replication/verify_recording.py) from archive hashes through per-block queues to published totals. Recalculate one condition from [blocks.csv](research/journal_replication/results/blocks.csv) by filtering to one method, route set and pace and summing hits. Check against [comparison.csv](research/journal_replication/results/comparison.csv).
- **26 min** — Give a practice defense with the [paper](delivery/journal/Tracepoint-Journal-Paper.pdf) closed. Explain preprocessing, training, fixed inference, evaluation controls and the case demonstration. Open the viewer only when showing your evidence.
- **20 min** — Check your work. Primary/primary/native sums to 13 hits in 60 reviews. Show where that row came from, why the independent production-call outcome reversed, and which question the current enterprise data leave open. Finish with one proposed measurement and the reference labels it would need.

## Where the rest of the implementation fits

| When you want to understand… | Start here and follow the named responsibility |
|---|---|
| Records → time groups → model inputs | [Parsing](src/latmove_tgn/data/lanl_parser.py), [split assignment](src/latmove_tgn/data/splits.py), [historical feature state](src/latmove_tgn/features/causal_features.py) |
| Model training → frozen inference | [Upstream TGN](third_party/tgn/model/tgn.py), [trainers](src/latmove_tgn/training), [model implementations](src/latmove_tgn/models), [inference bundle](src/latmove_tgn/streaming/bundle.py) |
| Event scores → thresholds → results | [Event metrics](src/latmove_tgn/evaluation/event_metrics.py), [threshold selection](src/latmove_tgn/evaluation/thresholds.py), [reporting](src/latmove_tgn/reporting) |
| Earlier alert paths → independently verified pairs | [build_paths](src/latmove_tgn/paths/builder.py) links alerts by time and direction. The [observed pair scorer](scripts/observed_auth_replay.py) builds and orders candidates for receipt evaluation. |
| Local application and release | [Tracepoint web app](scripts/tracepoint.py), [case storage and review](scripts/ops_store.py), [integration tests](tests/test_tracepoint_app.py), [Windows packaging](scripts/package_journal_prototype.py), [release verification](delivery/journal/workstation-verification.json) |
| Earlier questions and extensions | [AuthChain simulator](src/latmove_tgn/datasets/authchain.py), [ordered-path generation](src/latmove_tgn/phase3/candidates.py), [external Windows audit](research/journal_windows_transfer/audit.py), [production-call transfer](research/journal_external/alibaba_rpc.py), [frozen TGN–GRU hybrid](paper/star_tgn_hybrid_v3/README.md), [Phase 3 release](delivery/phase3/README.md), [GUIDE incident triage](research/guide_org_v1/README.md), [Kev follow-up](research/guide_kev_v1/README.md), [continuity study](delivery/continuity-edition/README.md) and [verified-path study](delivery/observed-edition/README.md). Read each study's cohort, labels and review budget before comparing figures. |



# Tracepoint · Verified authentication paths

[Read the paper](Tracepoint-Paper.pdf) · [Open the interactive study](Tracepoint-Paths.html) · [Edit or rebuild the paper](Tracepoint-LaTeX-Source.zip)

## Present the result

Open the interactive study directly in a browser or extract the Windows kit and run **OPEN-TRACEPOINT.cmd**. From the workstation overview choose **Inspect verified paths**. The fitted holdout is the initial selection. The eight directed business routes in this capture were recorded after the model coefficients were frozen.

At five reviews per block the new fitted ranker recovered **16 of 384** receipt-linked transactions in **60 reviews**, compared with **7** for the frozen native-time model. Change the budget to see the other comparisons. Select a method, block and transaction to inspect the event IDs, timestamps and stage where that pair was retained or lost. The **Archived enterprise observations** panel reports the separate LANL coverage and ranked-queue experiments. Its publisher annotations identify individual sign-ins. The three controlled captures contain benign service transactions on one machine.

Across 12,550,270 unthinned LANL LogOns, 10 of the original 50 tagged terminals had at least one possible earlier sign-in in their shift. Seven of those ten had a closest predecessor over two hours earlier. In a separate check of shorter cold-start windows, two tagged terminals survived route selection, and both models retrieved zero in 231 reviews each. [Enterprise terminal ledger](evidence/lanl/terminals.csv) · [Window replay results](evidence/lanl/replay_summary.json).

## Use the local scorer

In a Command Prompt opened in the extracted kit, run these two commands. The first consumes only the passive observations and writes a new directory. The second verifies its seal and evaluates it against the separate completion journal.

~~~bat
SCORE-PATHS.cmd score evidence\capture-confirm\passive.jsonl my-review --calibrated
SCORE-PATHS.cmd evaluate evidence\capture-confirm\passive.jsonl evidence\capture-confirm my-review
~~~

Open **Score another passive log locally** in the study and choose `my-review\queues.csv`. The fitted model, baseline models and CPU runtime are included. The viewer reads the selected file locally.

For another capture use one integer `block_id` per review period and integer epoch `timestamp_ns` for each observation. Each line of the input JSONL must also contain `event_id`, `source_host`, `destination_host`, `principal` (string or null), `outcome` (`success` or `failure`) and `authentication_type`. Event IDs must be unique across the input. A source with only whole-second precision should preserve equal timestamps. See the included passive file for the format. The label-free scoring step works by itself. If independently confirmed references are available, the optional evaluation accepts a JSONL with `block_id`, `first_event_id` and `second_event_id`. Partial reference lists measure recovery of the listed pairs; they cannot establish general precision.

## Reproduce in the project

Use the project Python environment. The Windows commands above correspond to `python -m scripts.observed_auth_replay`. For the fast and slow development captures omit `--calibrated` to recover their original three-arm score seals. For the prospective capture include it. To reproduce the development fit into a new directory run the following from the checkout.

~~~powershell
.\.venv\Scripts\python.exe -m scripts.observed_path_fit --out .build/observed-refit/path-model.json
.\.venv\Scripts\python.exe -m scripts.build_observed_view
.\.venv\Scripts\python.exe paper/observed-edition/build.py
~~~

The `evidence` folder includes each passive log, its separate completion journal, all candidate pairs, ranked representatives, per-block counts and miss reasons. The original LANL files are sizable and distributed by their publisher. Recomputing the enterprise experiments in the checkout requires those files and the prior portable test partition. Commands and source checksums are in the accompanying scripts and evidence receipts. [LANL data and annotation definitions](https://csr.lanl.gov/data/cyber1/)

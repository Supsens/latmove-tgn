# Tracepoint · Authentication continuity study

[Read the research paper](Tracepoint-Paper.pdf) · [Open the interactive study](Tracepoint-Study.html) · [Edit the paper and regenerate its exhibits](Tracepoint-LaTeX-Source.zip)

## Present the prototype

Extract the entire Windows x64 kit to a writable local directory. Open **OPEN-TRACEPOINT.cmd** and select **Explore archived study** from the workstation overview. Keep the launcher open while presenting. Ctrl+C in the launcher stops the workstation. From the source checkout, the ordinary **Start-Tracepoint.cmd** opens the same application. The study HTML also opens directly in an offline browser.

1. Open **Earlier misses** to see why the previous graph model found 16 of 779 prefixes. Every reference reached the ranking stage. At five reviews across eight shifts, the maximum possible recovery was 40. Of the 24 other reviewed pairs, eleven were ordinary simulated chains and seven spanned separate scenarios.
2. Open **Synthetic evaluation** to compare four rankers on sixteen fresh draws. At five reviews per shift, the earlier graph head found 35 exact prefixes, the prespecified continuity model found 39, and the account/protocol agreement model found 46. Each head received 80 reviews for 1,556 eligible references.
3. Open **Archived sign-ins** and select a model, shift and pair rank. Inspect the two observed LANL event IDs and timestamps. Across 250,050 recorded sign-ins and 27 shifts, all 50 publisher-tagged events lacked an eligible earlier incoming record at their source. Reading the primary terminal-tag result alongside this coverage count explains why changing the ranker could not help. An exploratory mixed queue with one standalone event slot per shift recovered four tags. An equal-budget individual-event control recovered thirteen.
4. Open **Score a log** to inspect rankings computed from a separate passive sign-in log. The score archive belongs to the selected replay. The case journal is a separate workflow.

## Run the frozen models

From a Command Prompt in the extracted kit, score the included example and create an output file:

~~~bat
SCORE-LOG.cmd --out my-first-replay.json
~~~

Select the resulting file in **Score a log** to inspect the ranked event pairs, accounts' continuity indicators and scores. The example includes a shift with no eligible pair. A new output filename is required for each saved replay.

For your own authorized normalized JSONL export, run:

~~~bat
SCORE-LOG.cmd observations.jsonl --site local --budget 5 --out my-log-review.json
~~~

Each line needs a unique event ID, integer timestamp in seconds, source host, destination host, authentication type, logon type and success flag. An optional source account supports the continuity comparison. Open `artifacts/continuity-edition/example.jsonl` from the kit or project root to see the accepted format. Use one site per replay. The scorer runs locally and resets history at each eight-hour boundary. Evidence needed before a boundary may be absent. A route score ranks a lead for review.

## Reproduce the study in the full project

Use the existing Python 3.11 project environment and retained data. From the project root in PowerShell:

~~~powershell
.\.venv\Scripts\python.exe -m scripts.continuity_misses --out .build\continuity-check\evidence
.\.venv\Scripts\python.exe -m scripts.continuity_study --out .build\continuity-check\evidence --model-dir .build\continuity-check\models
.\.venv\Scripts\python.exe -m scripts.continuity_lanl --out .build\continuity-check\evidence --model-dir .build\continuity-check\models
.\.venv\Scripts\python.exe paper\continuity-edition\build.py --evidence .build\continuity-check\evidence --out .build\continuity-check\paper
~~~

The [fresh-draw measurements](evidence/synthetic_budgets.csv), [paired comparisons](evidence/synthetic_paired.csv), [LANL shift results](evidence/lanl_shifts.csv), [event coverage audit](evidence/lanl_tag_coverage.csv), and [fallback comparison](evidence/lanl_fallback.csv) retain their numerators and denominators. The two evidence receipts record input and prediction digests. The Windows kit carries the scoring runtime and measured evidence. Regenerating the LANL experiment requires the prepared data archive referenced in the project. LANL publishes event-level red-team annotations. A tagged event supplies no verified causal link to its neighbor. [Dataset and annotation definitions](https://csr.lanl.gov/data/cyber1/)

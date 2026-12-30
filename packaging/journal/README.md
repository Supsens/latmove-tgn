# Tracepoint journal workstation

Extract the ZIP to a writable local folder on Windows x64. Double-click OPEN-TRACEPOINT.cmd and choose **Inspect verified paths**. The app runs on the loopback interface using the included Python runtime and models. Use **Open guided investigation** to inspect supporting records and document a review decision. You can also open delivery/journal/Tracepoint-Paths.html directly in a browser while offline.

The viewer opens on the held-out capture. Select a block, method and transaction to inspect the two event IDs and their caller-receipt linkage. The route-cap comparison uses five reviews per block. The route-by-cadence panel summarizes the separately recorded replication. To inspect a queue, expand **Score another passive log locally** and open evidence/study-confirm/queues.csv. Select a method and block. These rows are scored candidates; verifying a pair requires independent evidence.

## Offline scoring and verification

Run these commands from the extracted folder using Command Prompt. Choose a fresh output directory for each scoring run. The first two commands reproduce the archived confirmation design. The next two add the shortest-gap comparator.

~~~bat
SCORE-PATHS.cmd score evidence\capture-confirm\passive.jsonl my-scores --calibrated
SCORE-PATHS.cmd evaluate evidence\capture-confirm\passive.jsonl evidence\capture-confirm my-scores
SCORE-PATHS.cmd score evidence\capture-confirm\passive.jsonl my-gap-scores --calibrated --shortest-gap
SCORE-PATHS.cmd evaluate evidence\capture-confirm\passive.jsonl evidence\capture-confirm my-gap-scores
engine\python.exe -B -m research.journal_review_policy.evaluate
engine\python.exe -B -m research.journal_replication.verify_recording research\journal_replication\recording.zip research\journal_replication\results
~~~

The recording verifier checks 16 manifests, 48 blocks, 1,536 transaction receipts and 144 five-review queues. The three original captures and their sealed score outputs are in evidence/. The separate journal PDF and editable LaTeX project accompany this workstation.

## External evidence

The research/journal_external and research/journal_windows_transfer folders contain the analysis code, source references and published aggregates. To reproduce the external Windows audit or RPC results, these commands obtain the pinned inputs from the corresponding publishers. The RPC follow-up needs both prefixes, so run the three RPC commands in order. The attrition program checks the original numeric queue seals before calculating stage losses.

~~~bat
engine\python.exe -B -m research.journal_windows_transfer.audit --out my-windows-audit
engine\python.exe -B -m scripts.journal_rpc discovery --download
engine\python.exe -B -m scripts.journal_rpc followup --download
engine\python.exe -B -m scripts.journal_rpc attrition
~~~

The PicoDomain overlap audit is included as source and aggregates. Reproducing that separate legacy analysis needs the pinned public inputs and an external bsdtar program as described in its research notes.

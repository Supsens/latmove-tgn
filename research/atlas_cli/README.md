# Local sign-in review

Use Python 3.11 or later to score one de-identified JSON Lines file. The sampled workflow runs from this directory alone with the Python standard library. It reads local files and writes two reports. It starts no services, invokes no shell, and makes no network requests.

## Try the benign examples

Run these commands inside `research/atlas_cli`. Choose a new output directory each time.

```sh
python -B -S review.py fixtures/routine.jsonl --out run-one --reads 12
python -B -S review.py fixtures/backups.jsonl --out run-two
python -B -S review.py fixtures/boundaries.jsonl --out run-three --short
```

Open [the sample Markdown report](example/review.md) and [its JSON evidence](example/review.json) for the first command. Both models score routine synthetic activity. Their signals can disagree.

| Synthetic input | Sign-ins | Alerts | All candidate paths | What to inspect |
|---|---:|---:|---:|---|
| Routine access | 12 | 0 | 28 | Three overlapping paths consume 11 of 12 step reads |
| Scheduled backups | 4 | 3 | 0 | Removing source history reverses the three alerts |
| Boundary cases | 8 | 0 | 4 | Equal seconds, repeated sign-ins, unknown categories and directed flows |

Counts use the sampled model and the unrestricted path inventory. These examples test behavior. They cannot establish detection quality.

## Supply a file

Use one UTF-8 JSON object per line with exactly the fields below. The format follows the browser's local simulator. Blank lines are ignored. The CLI additionally rejects duplicate field names.

```jsonl
{"kind":"flow","end":90,"source":"host-a","destination":"host-b","protocol":"TCP","bytes":320}
{"kind":"auth","time":100,"source":"host-a","destination":"host-b","auth":"Kerberos","logon":"Network","success":true}
```

- Supply 1 to 2,048 nonblank records within 2 MiB, including at least one sign-in. Use a regular file on local storage. Keep accounts, credentials, names, labels and personal identifiers out of all fields.
- Use nonblank printable ASCII strings of 1 to 80 characters. Host aliases match exactly, including case and spaces. Other text fields are trimmed and lowercased. Unknown types share the model's unknown slot. The path ranker still distinguishes their normalized values.
- Express times in nonnegative whole seconds on one clock, up to `2^53 - 1`. Use JSON booleans for `success` and whole byte counts from 0 through `10^12`. TCP and UDP also accept the strings `"6"` and `"17"`.
- Pass `--out NEW_DIR` under an existing local parent. The CLI refuses an existing destination and never overwrites reports. Exit 2 indicates invalid arguments, input, model or file access. A write failure can leave incomplete output.

## Read the results

`review.md` shows up to ten sign-ins and ten paths. `review.json` contains every sign-in, full precision scores, thresholds, checkpoint digests, both endpoint histories, flow summaries, masked scores and every selected path. `local-0001` means the first nonblank record, including flows. `H0001` denotes the first host encountered in the original input. Unrecognized type values receive per-field aliases. Reports omit raw host names and input paths. Timestamps and behavior can still be sensitive. Keep both reports private.

**Event scores.** The sampled joint model starts with empty history and scores each group of equal timestamps before updating either endpoint. Each endpoint retains up to four strictly earlier incident sign-ins. Roles `1`, `-1` and `0` indicate source, destination and self-loop. The direction must match for flow completions in `[time − 1800, time)`. Aggregates use all matching flows. `recentFlows` lists at most the last eight matching record IDs. The three masks remove source history, destination history or flow inputs throughout the current and earlier events. A change equals the masked score minus the full score. It measures sensitivity, without establishing cause.

The sampled rule uses `score >= 0.717845618724823` before display rounding. The training sample was enriched and the scores are uncalibrated. The alert rate on another file is unknown. Missing history and missing flows can change decisions. If supplied, `--model continuous` loads `../atlas_continuous/results/examples.json`, checks its vocabulary release and weight shapes, then uses that export's cutoff and exact inclusion rule. It fails explicitly if unavailable. This choice changes the event model only. History still starts empty for each file.

**Candidate paths.** Offline Linkage considers all directed sign-ins except self-loops, including failures. Paths have two to five attempts, distinct hosts, a shared relay between consecutive attempts and gaps of 1 to 1,800 seconds. Proper subpaths count separately. `--short` keeps only paths of two or three successful sign-ins. Timing, competing traffic, type consistency and extensions from either end contribute to a linear margin. It uses the complete file, including later activity. Scores, alerts, account identities and reference labels play no part in ranking. Ties use a digest of the observations, then original record IDs. Changing input aliases can change ties. A path is an unverified review candidate. The ranker was fit on simulated data and its margin has no probability interpretation.

`--paths N` selects up to N candidates, default 20. Alternatively `--reads N` selects the longest ranked prefix within N steps, counting repeated positions again. Both budgets accept 1 to 80. Exceeding 50,000 joins, 20,000 candidates or 4,000,000 neighbor checks stops the entire path search, even in short mode. The CLI still returns complete event results with exit 0, warns on stderr and sets `queue.status` to `capacity_exceeded` and `queue.candidates` to `null`. Check this status before interpreting an empty list.

## Check the implementation

```sh
python -B -S test_review.py
python -B -S verify.py --local
python -B -S verify.py
```

The tests use temporary directories under this folder. The read-only `--local` verifier compares the pinned model and three input files against `browser.json`. That independent reference was measured with Node v24.19.0 using the browser's `simulate`, `graphScore`, `buildInventory` and `rankLinks` with local type normalization. Node is unnecessary to run the checks.

| Measured check | Result |
|---|---|
| 24 local sign-ins, four scores each | Maximum absolute error 3.47 × 10⁻¹⁸, identical decisions, histories and flow summaries |
| 32 local paths | Identical order and margins |
| 266 archived joint examples, four scores each | Maximum absolute error 3.515 × 10⁻⁷, 230 alerts and zero changed decisions |
| AuthChain v2 seed 42 | SHA-256 matches the full ordering of 2,648 Linkage candidates |

The full verifier additionally needs `../atlas_joint/joint.json`, `../atlas_decoder/results/{ledger.json.gz,view.json}` and `../../demo/atlas/{temporal.mjs,linkage.mjs,log1p.json}`. It checks model provenance and archived predictions. Add `--continuous` to check the optional export on its three fit and history combinations. These checks measure numerical agreement with saved evidence. Small floating-point differences can matter close to a cutoff. They do not validate alert rates on new networks.

`model.json` includes the joint seed-42 weights, vocabulary, inclusive rule and checkpoint digest, the v2 seed-42 Linkage coefficients, the browser's logarithm table and source file digests. It contains no example rows. The sampled workflow never loads archived study cases while scoring local files.

# Replication on fresh simulated futures

Local design, 12 December 2026. Hash this file before any new simulation draw. The two original AuthChain timelines and their path-ranking results were examined earlier. This is a conditional replication within a known simulator, without external registration or new enterprise incidents. No tuning, stopping, reseeding or draw filtering in response to outcomes.

## Frozen inputs

* Use the existing AuthChain generator (SHA-256 1c4fe74bc31179f6a15d13af144a1e50143ce9321f62f57091ed31eefdbbe40b). First reproduce both original CSV digests from seeds 2026 and 2027. Configuration v1 uses 4,000 background events with the chain parameter 0.25 and v2 uses 6,000 with 0.40. Keep the same 48 hours, host and account vocabulary, and four test names. Only the simulator seed will change.
* Keep each original history up to second 147600 exclusive. Training ends at 115200. Recover the vocabulary and feature scaling only from the original training rows and check the archive. Restore the original post-validation feature history and TGN checkpoints at seeds 42, 43 and 44. Freeze their cutoffs and comparison operators.
* Freeze the validation-trained logistic models and standardization from the decoder ledger (SHA-256 f72f2c90d239531d47e148e5dfc79ce5ae27a8af9b8998b54c873f74d5cb268e). Use only the two account-free linkage fits with and without TGN risk. The original decoder source digest is dd28665a526a4ddf9068f85f6877395f63fedf7f3c1ddad3b47e148b2978728c.

## Draws

For each configuration independently, draw j = 1 through 50. Let H(x) be the integer represented by the full big-endian SHA-256 of the UTF-8 string x. Use the generator seed H(`atlas-replication/v1/{configuration}/{j}/future`), with configuration literally `v1` or `v2` and the decimal draw number unpadded. Generate a full fixture and retain only events in [147600, 172800). Earlier events from that fixture never enter the model. Every fresh test is a continuation of the same original history for its configuration.

The full timeline contains all test background rows and 30 sequences per withheld name. In the paired sparse timeline keep every test background row plus one complete reference chosen uniformly per name. For each name separately seed Python Random with H(`atlas-replication/v1/{configuration}/{j}/keep/{name}`) and take one choice from sorted reference names. Selection uses simulator membership only. It is a retrospective density intervention. Do not infer a real incident prior from either density.

Full-future ordinals start at the number of original training and validation observations. Sparse uses those same ordinals for retained observations, leaving gaps. Namespace identifiers by configuration and draw. Preserve the simulator's chronological order within tied seconds. Start each density and each draw from the same post-validation state and recompute the causal features and all TGN scores. All events at one second read the same earlier state. The event model receives no labels or scenario identifiers. Shared scores may change after thinning.

## Frozen queues

Build all sequences of two to five strictly ordered host-contiguous events with distinct hosts and gaps at most 1800 seconds. Keep subpaths and failures. The sequence rankers use the complete test interval offline. All methods use the same candidate inventory within a condition, with SHA-256 of the sequence of passive observations (time, endpoints, sign-in types) as the tie order. In case of identical passive sequences, use a secondary hash of their retained ordinals and disclose the count. No account equality enters these rankings.

Compare Linkage + TGN (primary), Linkage alone, the type-boundary rule followed by shortest mean gap, shortest mean gap alone and maximum TGN risk. Apply precisely the earlier definitions, including the logistic coefficients, without refitting. For context give the expected exact count under a uniform sample of 20 candidates. Also count the references with at least one TGN alert and those with every step alerted, giving the upper bound for alert-only exact reconstruction. Count generated references and include the perfect-ranking ceiling at 20 reviews.

## Estimands and uncertainty

An exact match requires identical ordered event IDs. The primary outcome is the number of exact paths among the first 20 ranked proposals, using all available if fewer. Keep zero-hit draws. The primary paired contrast is Linkage + TGN minus Linkage. Secondary comparisons subtract each fixed rule from the primary, and compare Linkage alone with the type-boundary rule. Repeat the comparisons for an 80-edge budget taking the longest ordered prefix that fits, charging each occurrence again. Report slots used, edge positions, recall, zero-hit frequency and the frequency of any exact match.

Average each outcome across the three fit seeds within a draw, then summarize the 50 futures separately per configuration and density. Keep same-draw comparisons paired. Report means and descriptive 95% percentile intervals by resampling 50 whole futures with replacement 20,000 times. Use one resampling schedule per configuration, shared by densities, methods, budgets and paired differences. Seed Python Random at H(`atlas-replication/v1/{configuration}/bootstrap`) and draw successive indices with randrange(50). Use the 500th and 19500th ordered bootstrap means, counting from one. Include paired win, tie and loss counts at the future level. Do not treat fits, events or paths within a draw as independent observations.

Interpret intervals as variation of estimated means across the simulator's futures conditional on the two frozen histories, weights, vocabulary, role assignments and generation rules. These are marginal intervals without multiplicity adjustment. Sparse and full share background and selected chains. Density changes history, candidate competition and prevalence together. Neither setting estimates external performance. Disclose implementation deviations, numerical discrepancies and any exploratory additions.

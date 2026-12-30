# Local sign-in review

**0 alerts** across 12 sign-ins and 3 flow records. 2 sign-ins had no prior endpoint history. 0 had an unrecognized authentication or logon type.

The sampled model flags an event when its unrounded score >= 0.717845618724823. Scores are research signals. These signals cannot confirm or rule out an incident.

## Highest-scoring sign-ins

Record numbers count nonblank input rows including flows. H codes identify hosts within this file. Prior counts show earlier sign-ins retained for each endpoint. The last column shows the largest change when one input group is removed, relative to the full score.

| Record | Second | Route | Outcome | Score | Alert | Prior (from / to) | Flows | Removed group and change |
|---|---:|---|---|---:|---|---|---:|---|
| local-0009 | 120 | H0005 → H0002 | success | 0.0259779 | no | 0 / 1 | 0 | destination history +0.0427 |
| local-0003 | 0 | H0001 → H0001 | success | 0.00790839 | no | 0 / 0 | 0 | no change |
| local-0004 | 110 | H0002 → H0002 | success | 0.00538585 | no | 0 / 0 | 0 | no change |
| local-0013 | 550 | H0006 → H0007 | success | 0.00107016 | no | 1 / 0 | 1 | source history +0.0147 |
| local-0001 | 120 | H0001 → H0002 | success | 0.00105722 | no | 1 / 1 | 1 | source history +0.0228 |
| local-0008 | 370 | H0003 → H0004 | success | 3.15e-06 | no | 1 / 2 | 0 | source history +0.00835 |
| local-0014 | 780 | H0007 → H0001 | success | 2.16862e-06 | no | 1 / 2 | 0 | source history +0.00579 |
| local-0006 | 165 | H0002 → H0004 | failure | 1.75909e-06 | no | 3 / 0 | 0 | source history +0.0202 |
| local-0011 | 220 | H0004 → H0004 | success | 6.38211e-07 | no | 1 / 1 | 0 | source history +0.000288 |
| local-0010 | 450 | H0004 → H0006 | success | 1.22299e-07 | no | 3 / 0 | 0 | source history +0.116 |

**Evidence for local-0009**

- The negotiate / network sign-in succeeded. Matching directed flows account for 0 bytes.
- No earlier sign-ins at the source.
- The destination history contains local-0004 (10 s earlier).
- Removing each input group separately gives source history 0.0259779 (no alert), destination history 0.0686973 (no alert), flows 0.0259779 (no alert).

## Candidate paths

Selected 3 of 28 candidates with two to five attempts, using 11 step reads under a budget of 12 reads. Each step follows the prior one within 1,800 seconds. The offline Linkage model uses timing, types and competing traffic across the batch. Event alerts do not affect its ranking.

The largest term is a signed contribution to the ranking margin. A margin is not an incident probability.

| Rank | Records in time order | Span (s) | Alerts | Margin | Largest term |
|---:|---|---:|---:|---:|---|
| 1 | local-0001 → local-0005 → local-0008 → local-0010 | 330 | 0 | +1.8107 | matching sign-in types +4.8614 |
| 2 | local-0001 → local-0005 → local-0008 → local-0010 → local-0013 | 430 | 0 | -0.0265 | same-type extensions +2.5028 |
| 3 | local-0008 → local-0010 | 80 | 0 | -1.4025 | matching sign-in types +4.8614 |

## Interpreting the review

This file starts with empty history. Equal-second sign-ins never see each other. Only matching directed flows that ended in the preceding 1,800 seconds count. Removing inputs measures sensitivity and cannot establish cause.

Check the original rows for expected activity before drawing conclusions. Tables show up to ten entries each. The file review.json includes every sign-in, prior record IDs, mask results and the full selected queue.

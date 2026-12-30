# Does the order of the two comparisons matter?

Local design, 12 December 2026. The [continuous study](../atlas_continuous/PROTOCOL.md) explains what changes along the sequence A, B, C, D. Its scores are still unknown. The sampled and short-interval results are already known. This supplement fills the other cells of a 2 × 2 × 2 design for the authentication-only detectors to examine dependence on the order of the contrasts. The primary comparison and controls of the original protocol do not change.

## Design

Use the same frozen models at seeds 42–44, fitted on either sampled or uninterrupted histories. For each fit, restrict replay writes to the original 450,700 retained observations or let all of the first 30 days of logins write. Independently, score just the 250,050 test queries or all 66,599,593 test logins. All 50 reference tags appear in both queues. The write schedule remains the same for both evaluation queues. Test queries outside the write schedule affect no other login. Carry earlier events through split boundaries. Use the 31-channel encoder with the four flow channels disabled.

The new cells use only sampled writes and score every query, including queries that do not update host state. Index the four most recent, strictly earlier messages from the sampled schedule for each endpoint. Ties must agree with the fixed reference encoder. Evaluate the sampled queries again under this implementation. Compare every frozen sampled prediction and alert to the original study and check that no target order changed. Report any numerical discrepancies. Require absolute score difference below 0.000001, no alert changes and absolute AP difference below 0.000000000001. The continuous report supplies the other cells with identical query ordinals. Preserve daily rank ledgers for both queue sizes.

## Quantities

Report all eight observed APs per seed. The sampling policy is an intervention on a fixed recorded stream, including the possibility of using outcome labels to decide which events reach history. A thinned history that retains tags while scoring every event is an offline diagnostic. One cannot select those writes without knowing future annotations in advance.

Separately by training policy, denote the AP for history i and evaluation queue j by y(i,j), where 0 is sampled and 1 is uninterrupted. Compute the history change at each fixed queue size and the queue change at each fixed history. Their common difference of differences is

    I = y(1,1) − y(1,0) − y(0,1) + y(0,0).

An additive decomposition along a single order can depend on that order when I differs from zero. Report the arithmetic average of the two marginal history changes and the average of the two marginal queue changes. These two averages must sum to the total AP difference y(1,1) − y(0,0). Also compute the same contrasts using base-10 log AP. All denominators are positive and all tags are retained. Ties count in full, so AP is positive even if all scores coincide. The log scale gives a multiplicative comparison when AP varies by several orders of magnitude. No threshold, deployment estimate, causal fraction of incident risk or statistical significance follows from these contrasts.

Use the same decomposition after removing each whole day from the query population alone. Histories remain as observed. Report bounds across the nine omissions as a sensitivity check. Seeds index repeated model fits and days are dependent slices of one exercise.

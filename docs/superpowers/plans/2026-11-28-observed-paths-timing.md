# Separate slow-workflow sensitivity

The primary capture spans 3.615 seconds of ordinary local application traffic. Subsecond relay delays make the old whole-second representation especially coarse. Before inspecting the primary rankings, register one further capture to check what happens when many service calls cross second boundaries.

Keep the same source implementation, routes, 12 blocks, block population, overlapping execution limit, principals, controls, scores and review budgets. Use seed 20261129, 20–40 ms between submissions and 0.5–2.5 seconds of ordinary relay processing delay, with the same fixed delay formula and 30 ms block gaps. Retain the first fully reconciled run; report the actual duration, and verified-pair counts separately from the brief run for all three methods. Do not pool captures as independent sites. Do not use either capture for further ranking selection.

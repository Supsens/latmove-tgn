# When can we call the temporal graph detector reliable in the field?

The current role is **shadow scoring**: the graph emits a ranking and a proposed flag, without automatically opening a case, blocking a sign-in, or changing a network. A working parser and a convincing path on screen do not establish detection accuracy.

## A practical acceptance test with an authorized SOC

1. **Before seeing any incidents**, agree which systems and source clocks are covered; define the analyst's maximum daily reviews, the operational meaning of an incident, and the minimum useful first-step or path recall. Record the model, preprocessing and threshold hashes. Define an incident family independently of the detector and specify which families are absent from development. Keep controls such as history-aware XGBoost as well as the graph model.
2. **Score one complete subsequent window** of authorized, pseudonymized sign-ins from a separate capture. Preserve source and destination, outcome, observed time, and event linkage. Report missing host or time fields, timezone conversion, warm-up, and ingestion gaps. Do not silently remove busy days, non-alerts, or intervals with no incidents. A cohort selected by this detector's alerts cannot measure the incidents it missed.
3. **Have responders establish the reference without seeing model rankings.** Record confirmed incidents, independently supported ordered steps, observation coverage, review status, and independently sampled nonalerts. Allow “unknown” or “unobservable”; do not label those benign. If only isolated annotated events are available, evaluate those events but do not score exact-path correctness.
4. **Compare the same records and budget.** Report the full event ranking where suitable labels exist, realized alerts per day, separate incident recall, first recorded step coverage, time to the first qualifying alert, and exact ordered recovery. Match by incident rather than by hostname alone. Show per-family results and variation across days and incidents. A period without known incident labels can measure intake coverage and workload only.
5. **Decide promotion with the SOC.** If the pre-agreed workload is exceeded, if small numbers leave uncertainty too wide, or if an independent reference is unavailable, continue in shadow. A test at one site supports claims about that site/window, not about all unknown future attacks.

## Why the current data are not interchangeable

- The [LANL corporate release](https://csr.lanl.gov/data/cyber1/) contains real enterprise observations and sanctioned red-team annotations. The project's prepared subsets retained positives at a higher rate than background events. Reusing its already examined test period is engineering development, not a blind production trial.
- [Microsoft's Latte study](https://www.microsoft.com/en-us/research/publication/latte-large-scale-lateral-movement-detection/) describes evaluation on a confirmed enterprise intrusion and a separate penetration test. Its publication page is not an event-stream download for this project; its reported numbers are not ours.
- [COMISET's public dataset card](https://zenodo.org/records/15375146) distinguishes university operational logs from laboratory attack runs. Do not combine attacks from the lab with operational background and call the result observed enterprise incidents.

Do not email private logs, upload them to notebooks, or commit real analyst case files to this repository. An organization must authorize the data use and retention first; an aggregate measured locally is sufficient to begin reviewing workload.

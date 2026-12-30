# LANL: reranking the frozen XGBoost analyst queue

This is step 4 of the frozen LANL Kev replay protocol. All four methods rank precisely the same selected events within each split. Membership uses only the archived seed-42 raw XGBoost score at its inclusive validation-selected threshold, 0.1409430205821991. Average precision (AP) here is conditional on reaching this queue, not a new alert rule or full-stream Kev AP. Test reachability is capped at 37 of the 50 published annotations. An unmatched event is not established to be benign.

The two Kev scores use the original local single-example BF16 forward on the RTX 3050, with released and previously tuned heads, unchanged weights, eleven inputs, prompt, and temperatures. Per-event predictions and their hardware receipt stay in the project's restricted study directory and are not included in this aggregate folder. No cloud jobs are involved.

The original local queue loader requests a nonexistent validation column called `score`. The launcher uses the pre-existing cloud packaging function that reads the correct `anomaly_score` from that same digest-pinned file; no numeric transformation is applied. It requires the resulting ordered keys to match the already frozen private cloud bundle and calls the original `run_replay.run_predictions`. The independent audit reconstructs both queues afresh from the source XGBoost and TGN archive members, instead of reusing that selection function. The CSV distinguishes test and validation, and the receipt names the CSV digest.

With existing project archives and Python environment, from the project root:

```powershell
.\.venv\Scripts\python.exe -B results_final_delivery/lanl_kev_queue_v1/queue_audit.py verify
.\.venv\Scripts\python.exe -B results_final_delivery/lanl_kev_queue_v1/queue_audit.py rebuild --out .build/new-queue-audit
.\.venv\Scripts\python.exe -B -m unittest discover -s results_final_delivery/lanl_kev_queue_v1 -p test_audit.py
```

The optional `infer` command is for an original checkout that **does not yet contain the raw queue**. It refuses to replace existing predictions. First set the documented offline environment from `results_tgn_jev_study/kev_pointer_rtx3050_seed42/README.md`; all source and model files must already be present. For normal verification and regeneration, inference is unnecessary.

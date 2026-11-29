# Kev-0.8B pointer-head pilot on RTX 3050

On the same chronological validation sample (104 rows, 52 published annotations), average precision was **0.5447** for released Kev, **0.8755** after tuning its pointer head, and **0.9656** for logistic regression on the original numeric features. The supervised fit used 256 labeled requests, seed 42, eight epochs of AdamW, and a frozen BF16 backbone with the released LoRA merged into it. Only the pointer head changed. The successful run took 63.94 seconds including file verification, inference, and training, excluding the download. Peak PyTorch CUDA allocation was 1.52 GiB and reservation was 1.64 GiB on the 4 GiB NVIDIA GeForce RTX 3050 Laptop GPU.

This is a retrospective, balanced case-control pilot: the target is membership in the published LANL annotations, and a row without a match has unknown actual attack status. The scores are not calibrated attack probabilities or estimates of operational precision; this is one split and one seed, and it does not test hosted Jev, a full LoRA retrain, or a production alert workflow.

## Inputs and artifacts

- `../kev_label_proxy/{train,validation}.jsonl`: TypeSafe-shaped requests. Model input is only the 11 numeric state fields and the `noul` question instructions; labels, row IDs, timestamps, and other metadata are excluded from encoding. The training and validation samples are disjoint and validation strictly follows training.
- `../kev_label_proxy/logistic_validation.parquet`: untouched same-row logistic reference. Its event IDs, timestamps, labels and order were checked against `validation_scores.csv`.
- `validation_scores.csv`: one row per validation event, with `event_id`, `timestamp`, `published_annotation` (0/1), `released_score` (released temperature), `released_raw_score` (temperature 1), and `tuned_head_score` (temperature 1, no calibration fit). Each model score is the two-option softmax probability for `true`.
- `metrics.json`: exact model revisions, recipe, environment, hashes, parity check, and validation metrics independently recomputed from the saved predictions. `tuned_pointer_head.safetensors` holds only the tuned head and requires the same frozen model for reuse.

## Offline rerun from the project root (PowerShell)

Use the existing `.venv` with Python 3.11.15 and CUDA PyTorch `2.11.0+cu128`. This was an isolated overlay on the existing working CUDA environment, outside the vendor's declared Python and torch ranges. The two overlays contain vendor-locked Transformers `5.17.0`, PEFT `0.21.0`, Accelerate `1.15.0`, Hub `1.32.0`, tokenizers `0.23.2`, and safetensors `0.8.0`. The reference PyTorch kernels were used (no `causal_conv1d` or `flash-linear-attention`).

```powershell
$env:PYTHONPATH="$PWD/.build/kev-py311-overlay;$PWD/.build/kev-py311-peft;$PWD/.build/kev-pinned-modules"
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:HF_HUB_OFFLINE = '1'
$env:TRANSFORMERS_OFFLINE = '1'
$env:HF_HUB_DISABLE_TELEMETRY = '1'
.venv/Scripts/python.exe -u results_tgn_jev_study/run_kev_pointer_pilot.py `
    results_tgn_jev_study/kev_label_proxy .build/kev-local-release .build/kev-local-base `
    results_tgn_jev_study/kev_pointer_rtx3050_seed42_replay01 --feature-batch 1
```

Use a **new, nonexistent** output path for every rerun; the runner refuses to overwrite an existing output directory. `--feature-batch 1` matches the inference geometry of the canonical single-row forward call. In a same-row check, BF16 batch=8 produced 0.3374625 versus the canonical 0.3322999, exceeding the fixed 0.005 parity tolerance. The one-row cached path matched the canonical forward exactly on that check, without changing the training minibatch of 16 or the parity tolerance.

## Rebuilding a missing local cache

- Source: [Kev 1.0 release](https://github.com/jaredpalmer/kev/releases/tag/kev-1.0), commit `6b719c3c3f367295f6ef336f4f751cf5ff970abc`. The original used a verified `kev` package projection under `.build/kev-pinned-modules`. A fresh checkout at that exact commit is equivalent for imports: use its repository root instead of the projection in `PYTHONPATH` and check `git rev-parse HEAD` before loading it.
- Release cache `.build/kev-local-release`: put `adapter_config.json`, `adapter_model.safetensors`, and `head.pt` from [the pinned Kev-0.8B Hub revision](https://huggingface.co/jaredpalmer/kev-0.8b/tree/bf75a6a8848ea6960ff2ed108d9ed44c2941174f) here.
- Base cache `.build/kev-local-base`: put `config.json`, `model.safetensors.index.json`, `model.safetensors-00001-of-00001.safetensors`, `tokenizer.json`, and `tokenizer_config.json` from [the pinned Qwen3.5-0.8B-Base revision](https://huggingface.co/Qwen/Qwen3.5-0.8B-Base/tree/dc7cdfe2ee4154fa7e30f5b51ca41bfa40174e68) here. The weight shard is 1,746,942,600 bytes. The runner checks all eight files' SHA-256 digests before loading (see `metrics.json` for expected digests), and no evaluation data is sent to the Hub.
- If the overlay directories are absent, rebuild them without replacing the CUDA PyTorch install:

  ```powershell
  uv pip install --target .build/kev-py311-overlay --python .venv/Scripts/python.exe `
      'transformers==5.17.0' 'huggingface-hub==1.32.0' 'tokenizers==0.23.2' 'safetensors==0.8.0'
  uv pip install --target .build/kev-py311-peft --python .venv/Scripts/python.exe --no-deps `
      'accelerate==1.15.0' 'peft==0.21.0' 'psutil==7.2.2' 'tqdm==4.70.1' 'packaging==26.4' 'pyyaml==6.0.4'
  ```

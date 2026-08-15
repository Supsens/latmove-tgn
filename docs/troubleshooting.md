# Troubleshooting

## `uv` is not recognized

Install from the official instructions at <https://docs.astral.sh/uv/getting-started/installation/>, reopen PowerShell, and verify:

```powershell
uv --version
```

Do not install packages into a global Python interpreter. `uv sync --extra dev` creates `.venv/` locally.

## LANL email or token error

The default institutional mirror does not require an email. This section applies
only when explicitly using `-DownloadSource official-token`.

Set the email only for the active PowerShell process:

```powershell
$env:LANL_DOWNLOAD_EMAIL = "your-address@example.com"
```

The official server can invalidate short-lived tokens. Rerun the command; a
compatible partial range set resumes with a fresh token.

## Download interrupted

Keep `auth.txt.gz.parts.json` and every matching
`auth.txt.gz.segment-*.part` file together, then run the same command again. The
downloader validates the resume layout and every returned `Content-Range` before
assembly. Do not rename or mix partial files from different sources manually.

## Insufficient disk

The main script requires at least 5 GB free before starting and the downloader performs a larger file-specific check. Free space on the drive containing `MajorProject`; do not point a recursive delete at the project root.

## CPU execution / no GPU in PyTorch

The default `uv sync` install on Windows often pulls the **CPU-only** Torch
wheel (`2.x+cpu`). A laptop GPU then sits unused even though `nvidia-smi`
works.

Install a CUDA Torch build into `.venv` (driver 13.x can use the cu128 runtime):

```powershell
uv pip install torch --index-url https://download.pytorch.org/whl/cu128
.\.venv\Scripts\python.exe -c "import torch; print(torch.cuda.is_available(), torch.cuda.get_device_name(0))"
```

Then set `experiment.device: auto` (already the paper config) and rerun
training. Do not compare those scores bit-for-bit with the older CPU paper
snapshot.

If `torch.cuda.is_available()` is still false, the wheel does not match this
GPU/driver. Try `cu126` instead of `cu128` on the same command.

## A run already exists but is invalid

The pipeline refuses to overwrite an immutable run whose hashes or required files fail validation. Preserve it for diagnosis, then move that exact run directory out of `artifacts/runs/` and rerun. Do not delete every run unless you intend to retrain the matrix.

## `results/` was deleted

This is supported:

```powershell
.\run_project.ps1 -ReuseArtifacts
```

If this says no runs exist, execute `./run_project.ps1` without the reuse switch.

## API or dashboard port already in use

Use alternate ports:

```powershell
.\start_app.ps1 -ApiPort 8100 -DashboardPort 3100
```

If the dashboard API port changes, set `NEXT_PUBLIC_API_BASE_URL` before starting the dashboard or keep the default API port 8000.

## Dashboard says API unavailable

Check:

```powershell
Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8000/health
Get-Content artifacts\app-logs\api.err.log
```

The response should be `{"status":"ok"}`.

## Next.js native SWC warning on Windows

The scripts explicitly use the supported Webpack build/dev path because this machine loads the Next.js WASM compiler but rejects the native SWC DLL. This warning does not invalidate a successful `next build --webpack`. Do not remove `--webpack` unless the native binary is known to load.

## Chrome end-to-end test cannot start

The Playwright configuration uses the installed Chrome channel to avoid downloading another browser. Install Google Chrome or run:

```powershell
.\verify_project.ps1 -SkipBrowserTests
```

Skipping the browser test should be documented; TypeScript, unit, and production-build gates still run.

## OneDrive synchronization slows work

Raw archives, Parquet, checkpoints, `node_modules`, and `.venv` are numerous/large. Let OneDrive finish syncing and exclude ignored build/cache directories from on-demand cleanup. Never edit a run while it is being generated; staging directories are published atomically.

## Full research run takes too long

Use `configs/dev.yaml` only to test mechanics. For paper work, reduce laptop subset/event/epoch limits only in a new documented configuration and do not compare results from differently selected datasets as if they were the same experiment.

## Results validation hash mismatch

Generated files were modified after build or the build was interrupted. Rebuild from immutable runs:

```powershell
.\run_project.ps1 -ReuseArtifacts
```

Do not manually edit generated CSV/figure content and then claim the manifest still validates.

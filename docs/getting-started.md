# Earlier LANL research dashboard

For the current project, open the [Tracepoint Atlas walkthrough](../START-HERE.md). This guide covers the earlier Next.js dashboard, its research API and the `latmove_tgn` experiment pipeline. See the [repository map](repository-map.md) for other applications.

## Start the dashboard on Windows

Install [uv](https://docs.astral.sh/uv/) and [Node.js with npm](https://nodejs.org/). From PowerShell at the repository root:

```powershell
uv sync --locked --extra dev
npm --prefix dashboard ci
.\.venv\Scripts\python.exe scripts\build_results.py --output results --validate-only
.\start_app.ps1 -OpenBrowser
```

- [Home](http://127.0.0.1:3000/) runs a controlled demonstration. Wait for background sign-ins and select **Launch lateral attack** to show the planted three-hop route. The demo generates its own events.
- [Research lab](http://127.0.0.1:3000/research) uses saved experiment outputs. The replay selector lists locally available runs named in the [results manifest](../results/manifest.json). A fresh checkout lacks the ignored `artifacts/runs/` cache. You can still inspect the [saved comparison table](../results/tables/comparison.csv) directly.
- [API documentation](http://127.0.0.1:8000/docs) describes the endpoints. Check [health](http://127.0.0.1:8000/health) if the dashboard cannot connect. Local logs are under `artifacts/app-logs/`.

Run `.\stop_app.ps1` from the repository root to stop the recorded processes. Neither demonstration needs access to your network traffic.

## Read the results

The [archived dataset](../results/dataset_statistics.csv) contains **5,000 training**, **100,000 validation** and **50,700 test** events. The 700 matched labels are counted across the selected data. The current [paper configuration](../configs/paper.yaml) uses different sampling caps of 25,000, 100,000 and 100,000. A new run with this configuration is a separate experiment. The [Atlas studies](../research/README.md) also have their own splits and labels.

| Metric | How to interpret it |
|---|---|
| Average precision (AP) | How high the annotated sign-ins rank across thresholds. AP depends on the selected population. |
| Alert budget | The validation target is 10, 100 or 1,000 alerts per million events. Score ties and the frozen threshold can change the number actually raised. |
| Precision, recall and F1 | These use alerts at the frozen threshold. A model can rank some tags highly and still have zero F1 if none cross the cutoff. Untagged events can include unknown incidents. |
| Paths | LANL provides event annotations. The dashboard connects alerts for inspection. The controlled demo has its own known route. |

For a less sparse replay, select a run with the 1,000-per-million budget. Clear host filters and pause live playback to inspect a particular event. The [results guide](results-guide.md) describes the tables and confidence intervals.

## Optional: run a separate experiment

**Keep the archive intact.** [run_project.ps1](../run_project.ps1) defaults to the shared run cache and `results/`. Set fresh paths for the runs, reports and processed data before launching it. This older pipeline has a different protocol from the [Atlas 30-day study](../research/atlas_continuous/PROTOCOL.md).

For a LANL rerun, verify `data/raw/lanl/auth.txt.gz` and `data/raw/lanl/redteam.txt.gz` first. Copy the configuration, change `dataset.processed_dir` in the copy to `.build/lanl-01/processed`, and leave the source archives untouched:

```powershell
New-Item -ItemType Directory .build/lanl-01
Copy-Item configs/paper.yaml .build/lanl-01/paper.yaml
```

After editing the copy, run the following commands. Training can take hours. Use a new directory for subsequent attempts.

```powershell
.\run_project.ps1 -Config .build/lanl-01/paper.yaml -SkipDownload -RunRoot .build/lanl-01/runs -ResultsPath .build/lanl-01/results
.\.venv\Scripts\python.exe scripts\build_results.py --output .build/lanl-01/results --validate-only
```

Use the generated `dataset_statistics.csv`, `manifest.json` and comparison tables together. The default dashboard continues to use the archived package.

## CPU and GPU selection

Check the device visible in the project environment:

```powershell
.\.venv\Scripts\python.exe -c "import torch; print(torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'CPU')"
```

`experiment.device: auto` lets supported neural models use CUDA when available. In your copied YAML, set `device: cpu` to force CPU or `device: cuda` to require CUDA. If the GPU is absent, check the driver and [PyTorch installation options](https://pytorch.org/get-started/locally/) for the installed Python version. Record the package versions and hardware with the new results.

# Windows trained authentication replay

This local demo serves the original frozen auth-only TGN (`tgn-s42`) on CPU. It posts five sanitized authentication records to a loopback API. It does not perform logins, contact remote hosts, train or tune a model, or run the typed triage experiment.

The delivered [frozen bundle](../../artifacts/windows-trained-prototype/bundle/bundle.json), [verification receipt](../../artifacts/windows-trained-prototype/verification.json), and [recorded fixture](../../artifacts/windows-trained-prototype/fixture.json) are in `artifacts/windows-trained-prototype/`. The original [hosted replay decisions](evidence/session-01/lab-session01/decisions.json) are the numerical reference. The file and bundle identities are:

- Model: `42c5bc4cca174146189ae77bf0f7a2131840c8b216ad26e0fc5c573d9ddbae65`
- Bundle: `60fe71c2e3c3e1410f52fe4ebe9acdd396f17b707fc1752a43f42ff88a5f6a82`
- Training dataset: `3cb688d02bc7a99b26abd4b264d31b37d99f320b5c8ff8b811ba3452ea1682bb`

The threshold of `0.8578604459762573` is inclusive and came from the original validation rule. The 1,000-event warm-up remains enabled. Scores are uncalibrated, and the recorded demonstration alert is not evidence of independent detection efficacy.

## Start and replay

From the project root, use separate PowerShell windows for the two foreground servers. The API launcher prompts for distinct local read and write tokens, without echoing or persisting them. Choose new tokens for each manual run.

```powershell
# Window 1: start live inference on 127.0.0.1:8014
.\scripts\start_local_trained_demo.ps1 -Role Api
```

```powershell
# Window 2: start the production dashboard on 127.0.0.1:3004
# First build once with: Push-Location dashboard; npm run build; Pop-Location
.\scripts\start_local_trained_demo.ps1 -Role Dashboard
```

Open [the live dashboard](http://127.0.0.1:3004/live). Keep the default API URL, enter only the read token, and click **Connect**. In a third PowerShell window from the project root, submit the bundled fixture with the write token:

```powershell
.\scripts\start_local_trained_demo.ps1 -Role Replay
```

Select `#5` to inspect the alert and its evidence `fixture:auth:5`. Reposting the same records returns their original IDs without creating a second alert. Click **Disconnect**, then stop both foreground servers with Ctrl+C. To verify restart manually, pass the previous path printed by the API as `-Journal <path>`; otherwise the API gives each session a new `.build/phase2-windows-demo/` journal. Do not reuse a journal with a different bundle. The root `start_app.ps1` serves the older historical results API and is not used here.

## Re-run verification

The verifier needs the installed project Python/Node dependencies, a production dashboard build, local Chrome, and free loopback ports 8014 and 3004. From the project root, select a new, unused output directory:

```powershell
$proof = Join-Path (Get-Location) ('.build/trained-verification-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
node .\scripts\phase2_local_demo\verify-trained-demo.mjs (Get-Location).Path $proof
```

The script assembles the frozen bundle again from the project’s original cloud export/checkpoint, verifies the weights and receipt, and writes a new `verification.json`, screenshots, and generated test artifacts. It uses ephemeral random tokens and shuts down its test services. It does not overwrite the delivered bundle or evidence.

## What passed

On Windows 11, all five scores matched the hosted reference exactly (maximum absolute error 0; tolerance `1e-6`), with exact event IDs 1–5 and alert ID 5. The original API decisions and state epoch survived restart and duplicate redelivery. Missing or changed weights were rejected before a listener started. Sixteen focused streaming/API tests and the Next.js production build passed. Both loopback ports were closed after verification.

At 10 generated events/s over 100 records, p95 was **2.39 ms** for causal features plus scoring (250 ms target), and **3.58 s** from server receipt until the browser first inserted the row into the DOM (5 s target). The normal 2 s ordering allowance was active. This was a short warm-up-period check, not a 30-minute local throughput, local Wazuh deployment, or independent accuracy result.

The [desktop](../../artifacts/windows-trained-prototype/trained-alert-desktop.png) and [mobile](../../artifacts/windows-trained-prototype/trained-alert-mobile.png) screenshots show the selected alert. Chrome logged only a missing optional favicon and unused CSS prefetched for the linked research route; both live stylesheets and the prefetched stylesheet loaded successfully. No test journal or credentials are distributed with the proof package.

A [second verification from the delivered scripts](../../artifacts/windows-trained-prototype/verification-rerun.json) used the PowerShell replay entry point, reproduced exact score and ID parity, and measured 2.30 ms scoring and 3.67 s receive-to-browser p95 on the same 100-event workload.

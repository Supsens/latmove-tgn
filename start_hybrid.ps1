$ErrorActionPreference = 'Stop'
$projectRoot = $PSScriptRoot
$logDirectory = Join-Path $projectRoot '.build/hybrid-service'
New-Item -ItemType Directory -Path $logDirectory -Force | Out-Null
$env:NEXT_PUBLIC_API_BASE_URL = 'http://127.0.0.1:8013'
$env:LATMOVE_TGN_DASHBOARD_ORIGINS = 'http://127.0.0.1:3013,http://localhost:3013'
if (-not (Get-NetTCPConnection -LocalPort 8013 -State Listen -ErrorAction SilentlyContinue)) {
    $apiProcess = Start-Process -FilePath (Join-Path $projectRoot '.venv/Scripts/python.exe') -WorkingDirectory $projectRoot -WindowStyle Hidden -ArgumentList @('-m','uvicorn','latmove_tgn.api.hybrid_app:create_hybrid_app','--factory','--host','127.0.0.1','--port','8013') -RedirectStandardOutput (Join-Path $logDirectory 'api.log') -RedirectStandardError (Join-Path $logDirectory 'api.err') -PassThru
    $apiProcess.Id | Set-Content -LiteralPath (Join-Path $logDirectory 'api.pid')
}
if (-not (Get-NetTCPConnection -LocalPort 3013 -State Listen -ErrorAction SilentlyContinue)) {
    $dashboardProcess = Start-Process -FilePath (Get-Command node).Source -WorkingDirectory (Join-Path $projectRoot 'dashboard') -WindowStyle Hidden -ArgumentList @('node_modules/next/dist/bin/next','dev','--webpack','--hostname','127.0.0.1','--port','3013') -RedirectStandardOutput (Join-Path $logDirectory 'dashboard.log') -RedirectStandardError (Join-Path $logDirectory 'dashboard.err') -PassThru
    $dashboardProcess.Id | Set-Content -LiteralPath (Join-Path $logDirectory 'dashboard.pid')
}
Write-Output 'Hybrid dashboard: http://127.0.0.1:3013/hybrid'
Write-Output 'Read-only API: http://127.0.0.1:8013/docs'

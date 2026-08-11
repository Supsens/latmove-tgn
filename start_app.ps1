#Requires -Version 5.1
[CmdletBinding()]
param(
    [ValidateRange(1024, 65535)][int]$ApiPort = 8000,
    [ValidateRange(1024, 65535)][int]$DashboardPort = 3000,
    [switch]$OpenBrowser
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"
$ProjectRoot = $PSScriptRoot
$PreviousApiBaseUrl = [Environment]::GetEnvironmentVariable(
    "NEXT_PUBLIC_API_BASE_URL", "Process"
)

function Wait-HttpReady {
    param(
        [Parameter(Mandatory = $true)][string]$Url,
        [ValidateRange(1, 120)][int]$Seconds = 60
    )
    for ($Attempt = 0; $Attempt -lt $Seconds; $Attempt++) {
        try {
            $Response = Invoke-WebRequest -UseBasicParsing $Url -TimeoutSec 2
            if ($Response.StatusCode -ge 200 -and $Response.StatusCode -lt 400) {
                return $true
            }
        }
        catch {
            Start-Sleep -Seconds 1
        }
    }
    return $false
}

Push-Location $ProjectRoot
try {
    $Python = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
    if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) {
        if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
            throw "uv is required. See docs/troubleshooting.md."
        }
        & uv sync --extra dev
        if ($LASTEXITCODE -ne 0) { throw "Python dependency installation failed." }
    }
    $DashboardDirectory = Join-Path $ProjectRoot "dashboard"
    if (-not (Test-Path -LiteralPath (Join-Path $DashboardDirectory "node_modules"))) {
        Push-Location $DashboardDirectory
        try {
            & npm.cmd ci
            if ($LASTEXITCODE -ne 0) { throw "Dashboard dependency installation failed." }
        }
        finally {
            Pop-Location
        }
    }
    if (-not (Test-Path -LiteralPath (Join-Path $ProjectRoot "results\manifest.json"))) {
        throw "No validated results found. Run .\run_project.ps1 first."
    }

    $LogDirectory = Join-Path $ProjectRoot "artifacts\app-logs"
    New-Item -ItemType Directory -Force $LogDirectory | Out-Null
    $ApiUrl = "http://127.0.0.1:$ApiPort"
    $DashboardUrl = "http://127.0.0.1:$DashboardPort"
    $ApiProcess = $null
    $DashboardProcess = $null

    $ExistingApi = Get-NetTCPConnection -LocalPort $ApiPort -State Listen -ErrorAction SilentlyContinue
    if (-not $ExistingApi) {
        $ApiProcess = Start-Process -FilePath $Python `
            -ArgumentList @("-m", "uvicorn", "latmove_tgn.api.app:app", "--host", "127.0.0.1", "--port", "$ApiPort") `
            -WorkingDirectory $ProjectRoot -WindowStyle Hidden `
            -RedirectStandardOutput (Join-Path $LogDirectory "api.out.log") `
            -RedirectStandardError (Join-Path $LogDirectory "api.err.log") -PassThru
    }

    $ExistingDashboard = Get-NetTCPConnection -LocalPort $DashboardPort -State Listen -ErrorAction SilentlyContinue
    if (-not $ExistingDashboard) {
        [Environment]::SetEnvironmentVariable(
            "NEXT_PUBLIC_API_BASE_URL", $ApiUrl, "Process"
        )
        $NpmPath = (Get-Command npm.cmd -ErrorAction Stop).Source
        $DashboardProcess = Start-Process -FilePath $NpmPath `
            -ArgumentList @("run", "dev", "--", "--port", "$DashboardPort") `
            -WorkingDirectory $DashboardDirectory -WindowStyle Hidden `
            -RedirectStandardOutput (Join-Path $LogDirectory "dashboard.out.log") `
            -RedirectStandardError (Join-Path $LogDirectory "dashboard.err.log") -PassThru
    }

    if (-not (Wait-HttpReady -Url "$ApiUrl/health")) {
        if ($ApiProcess) { Stop-Process -Id $ApiProcess.Id -ErrorAction SilentlyContinue }
        throw "API failed to start. Inspect artifacts/app-logs/api.err.log"
    }
    if (-not (Wait-HttpReady -Url $DashboardUrl -Seconds 90)) {
        if ($DashboardProcess) { Stop-Process -Id $DashboardProcess.Id -ErrorAction SilentlyContinue }
        throw "Dashboard failed to start. Inspect artifacts/app-logs/dashboard.err.log"
    }

    $ApiOwner = (Get-NetTCPConnection -LocalPort $ApiPort -State Listen).OwningProcess
    $DashboardOwner = (Get-NetTCPConnection -LocalPort $DashboardPort -State Listen).OwningProcess
    $ProcessRecord = [ordered]@{
        api_pid = $ApiOwner
        dashboard_pid = $DashboardOwner
        api_url = $ApiUrl
        dashboard_url = $DashboardUrl
        started_at = [DateTimeOffset]::Now.ToString("o")
    }
    $ProcessRecord | ConvertTo-Json | Set-Content -Encoding UTF8 (
        Join-Path $ProjectRoot "artifacts\app-processes.json"
    )
    Write-Host "API:       $ApiUrl" -ForegroundColor Green
    Write-Host "Dashboard: $DashboardUrl" -ForegroundColor Green
    Write-Host "Process IDs were saved to artifacts/app-processes.json"
    if ($OpenBrowser) {
        Start-Process $DashboardUrl
    }
}
finally {
    [Environment]::SetEnvironmentVariable(
        "NEXT_PUBLIC_API_BASE_URL", $PreviousApiBaseUrl, "Process"
    )
    Pop-Location
}

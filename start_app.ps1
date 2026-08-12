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
$PreviousDashboardOrigins = [Environment]::GetEnvironmentVariable(
    "LATMOVE_TGN_DASHBOARD_ORIGINS", "Process"
)
$ApiProcess = $null
$DashboardProcess = $null

function ConvertTo-NormalizedCommandLine {
    param([AllowNull()][string]$CommandLine)
    if ($null -eq $CommandLine) { return "" }
    return $CommandLine.Trim()
}

function ConvertTo-CreationIdentity {
    param([Parameter(Mandatory = $true)]$CreationDate)
    return ([DateTime]$CreationDate).ToUniversalTime().ToString("o")
}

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
        }
        Start-Sleep -Seconds 1
    }
    return $false
}

function Assert-PortAvailable {
    param(
        [Parameter(Mandatory = $true)][string]$Service,
        [Parameter(Mandatory = $true)][int]$Port
    )
    $Listener = Get-NetTCPConnection -LocalPort $Port -State Listen `
        -ErrorAction SilentlyContinue
    if ($Listener) {
        throw "$Service port $Port is already in use. Stop that listener or choose another port."
    }
}

function Stop-SpawnedProcessTree {
    param([System.Diagnostics.Process]$Process)
    if ($null -eq $Process) { return }
    try {
        if (-not $Process.HasExited) {
            & taskkill.exe /PID $Process.Id /T /F 2>$null | Out-Null
            if ($LASTEXITCODE -ne 0) {
                Stop-Process -Id $Process.Id -Force -ErrorAction SilentlyContinue
            }
        }
    }
    catch {
        Stop-Process -Id $Process.Id -Force -ErrorAction SilentlyContinue
    }
}

Push-Location $ProjectRoot
try {
    if ($ApiPort -eq $DashboardPort) {
        throw "API and dashboard ports must be different."
    }
    Assert-PortAvailable -Service "API" -Port $ApiPort
    Assert-PortAvailable -Service "Dashboard" -Port $DashboardPort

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
    & $Python scripts\build_results.py --output results --validate-only
    if ($LASTEXITCODE -ne 0) {
        throw "Results validation failed. Rebuild with .\run_project.ps1 -ReuseArtifacts."
    }

    $LogDirectory = Join-Path $ProjectRoot "artifacts\app-logs"
    New-Item -ItemType Directory -Force $LogDirectory | Out-Null
    $ApiUrl = "http://127.0.0.1:$ApiPort"
    $DashboardUrl = "http://127.0.0.1:$DashboardPort"
    [Environment]::SetEnvironmentVariable(
        "LATMOVE_TGN_DASHBOARD_ORIGINS",
        "http://localhost:$DashboardPort,http://127.0.0.1:$DashboardPort",
        "Process"
    )
    $ApiProcess = Start-Process -FilePath $Python `
        -ArgumentList @("-m", "uvicorn", "--factory", "latmove_tgn.api.app:create_app", "--host", "127.0.0.1", "--port", "$ApiPort") `
        -WorkingDirectory $ProjectRoot -WindowStyle Hidden `
        -RedirectStandardOutput (Join-Path $LogDirectory "api.out.log") `
        -RedirectStandardError (Join-Path $LogDirectory "api.err.log") -PassThru

    [Environment]::SetEnvironmentVariable(
        "NEXT_PUBLIC_API_BASE_URL", $ApiUrl, "Process"
    )
    $NpmPath = (Get-Command npm.cmd -ErrorAction Stop).Source
    $DashboardProcess = Start-Process -FilePath $NpmPath `
        -ArgumentList @("run", "dev", "--", "--port", "$DashboardPort") `
        -WorkingDirectory $DashboardDirectory -WindowStyle Hidden `
        -RedirectStandardOutput (Join-Path $LogDirectory "dashboard.out.log") `
        -RedirectStandardError (Join-Path $LogDirectory "dashboard.err.log") -PassThru

    if (-not (Wait-HttpReady -Url "$ApiUrl/health")) {
        throw "API failed to start. Inspect artifacts/app-logs/api.err.log"
    }
    if (-not (Wait-HttpReady -Url $DashboardUrl -Seconds 90)) {
        throw "Dashboard failed to start. Inspect artifacts/app-logs/dashboard.err.log"
    }

    $ApiOwner = (Get-NetTCPConnection -LocalPort $ApiPort -State Listen |
        Select-Object -First 1).OwningProcess
    $DashboardOwner = (Get-NetTCPConnection -LocalPort $DashboardPort -State Listen |
        Select-Object -First 1).OwningProcess
    $ApiOwnerInfo = Get-CimInstance Win32_Process -Filter "ProcessId = $ApiOwner"
    $DashboardOwnerInfo = Get-CimInstance Win32_Process `
        -Filter "ProcessId = $DashboardOwner"
    $ProcessRecord = [ordered]@{
        api_pid = $ApiOwner
        dashboard_pid = $DashboardOwner
        api_launcher_pid = $ApiProcess.Id
        dashboard_launcher_pid = $DashboardProcess.Id
        api_command_line = ConvertTo-NormalizedCommandLine $ApiOwnerInfo.CommandLine
        api_creation_date = ConvertTo-CreationIdentity $ApiOwnerInfo.CreationDate
        dashboard_command_line = ConvertTo-NormalizedCommandLine $DashboardOwnerInfo.CommandLine
        dashboard_creation_date = ConvertTo-CreationIdentity $DashboardOwnerInfo.CreationDate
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
catch {
    Stop-SpawnedProcessTree -Process $DashboardProcess
    Stop-SpawnedProcessTree -Process $ApiProcess
    throw
}
finally {
    [Environment]::SetEnvironmentVariable(
        "NEXT_PUBLIC_API_BASE_URL", $PreviousApiBaseUrl, "Process"
    )
    [Environment]::SetEnvironmentVariable(
        "LATMOVE_TGN_DASHBOARD_ORIGINS", $PreviousDashboardOrigins, "Process"
    )
    Pop-Location
}

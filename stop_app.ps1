#Requires -Version 5.1
[CmdletBinding()]
param()

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"
$ProjectRoot = [IO.Path]::GetFullPath($PSScriptRoot).TrimEnd("\")
$RecordPath = Join-Path $ProjectRoot "artifacts\app-processes.json"

if (-not (Test-Path -LiteralPath $RecordPath -PathType Leaf)) {
    Write-Host "No app process record exists; nothing to stop."
    return
}

try {
    $Record = Get-Content -Raw -LiteralPath $RecordPath | ConvertFrom-Json
}
catch {
    throw "Cannot read artifacts/app-processes.json safely; no process was stopped."
}

function Get-RecordedProcessState {
    param(
        [Parameter(Mandatory = $true)][string]$Service,
        [Parameter(Mandatory = $true)][string]$PropertyName
    )
    if ($Record.PSObject.Properties.Name -notcontains $PropertyName) {
        return [pscustomobject]@{
            Service = $Service
            Status = "Stale"
            ProcessId = $null
            Process = $null
        }
    }
    $RecordedId = $Record.$PropertyName
    if ($RecordedId -isnot [int] -and $RecordedId -isnot [long]) {
        return [pscustomobject]@{
            Service = $Service
            Status = "Foreign"
            ProcessId = $RecordedId
            Process = $null
        }
    }
    $ProcessInfo = Get-CimInstance Win32_Process `
        -Filter "ProcessId = $RecordedId" -ErrorAction SilentlyContinue
    if ($null -eq $ProcessInfo) {
        return [pscustomobject]@{
            Service = $Service
            Status = "Stale"
            ProcessId = $RecordedId
            Process = $null
        }
    }
    $CommandLine = [string]$ProcessInfo.CommandLine
    $BelongsToProject = $CommandLine.IndexOf(
        $ProjectRoot,
        [StringComparison]::OrdinalIgnoreCase
    ) -ge 0
    if ($Service -eq "API") {
        $MatchesService = (
            $CommandLine -match "(?i)uvicorn" -and
            $CommandLine -match "latmove_tgn\.api\.app:create_app"
        )
    }
    else {
        $MatchesService = (
            $CommandLine -match "(?i)next" -and
            $CommandLine -match "(?i)dashboard"
        )
    }
    return [pscustomobject]@{
        Service = $Service
        Status = if ($BelongsToProject -and $MatchesService) { "Owned" } else { "Foreign" }
        ProcessId = $RecordedId
        Process = $ProcessInfo
    }
}

$States = @(
    Get-RecordedProcessState -Service "API" -PropertyName "api_pid"
    Get-RecordedProcessState -Service "Dashboard" -PropertyName "dashboard_pid"
)
$Foreign = @($States | Where-Object { $_.Status -eq "Foreign" })
if ($Foreign.Count -gt 0) {
    $Descriptions = $Foreign | ForEach-Object {
        "$($_.Service) PID $($_.ProcessId)"
    }
    throw (
        "Recorded process does not belong to this project/service: " +
        ($Descriptions -join ", ") + ". No process was stopped."
    )
}

foreach ($State in $States) {
    if ($State.Status -eq "Stale") {
        Write-Host "$($State.Service) process record is stale; no process was stopped."
        continue
    }
    Stop-Process -Id $State.ProcessId -Force -ErrorAction Stop
    Write-Host "Stopped $($State.Service) process $($State.ProcessId)."
}

Remove-Item -LiteralPath $RecordPath -Force
Write-Host "Removed artifacts/app-processes.json."

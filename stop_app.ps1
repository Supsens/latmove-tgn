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

function ConvertTo-NormalizedCommandLine {
    param([AllowNull()][string]$CommandLine)
    if ($null -eq $CommandLine) { return "" }
    return $CommandLine.Trim()
}

function ConvertTo-CreationIdentity {
    param([Parameter(Mandatory = $true)]$CreationDate)
    return ([DateTime]$CreationDate).ToUniversalTime().ToString("o")
}

function Get-RecordedProcessState {
    param(
        [Parameter(Mandatory = $true)][string]$Service,
        [Parameter(Mandatory = $true)][string]$PidPropertyName,
        [Parameter(Mandatory = $true)][string]$CommandLinePropertyName,
        [Parameter(Mandatory = $true)][string]$CreationDatePropertyName
    )
    if ($Record.PSObject.Properties.Name -notcontains $PidPropertyName) {
        return [pscustomobject]@{
            Service = $Service
            Status = "Stale"
            ProcessId = $null
            Process = $null
        }
    }
    $RecordedId = $Record.$PidPropertyName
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
    $IdentityPropertiesPresent = (
        $Record.PSObject.Properties.Name -contains $CommandLinePropertyName -and
        $Record.PSObject.Properties.Name -contains $CreationDatePropertyName
    )
    if (-not $IdentityPropertiesPresent) {
        return [pscustomobject]@{
            Service = $Service
            Status = "Foreign"
            ProcessId = $RecordedId
            Process = $ProcessInfo
        }
    }
    $RecordedCommandLine = $Record.$CommandLinePropertyName
    $RecordedCreationDate = $Record.$CreationDatePropertyName
    if (
        $RecordedCommandLine -isnot [string] -or
        $RecordedCreationDate -isnot [string]
    ) {
        return [pscustomobject]@{
            Service = $Service
            Status = "Foreign"
            ProcessId = $RecordedId
            Process = $ProcessInfo
        }
    }
    $CommandLine = ConvertTo-NormalizedCommandLine $ProcessInfo.CommandLine
    $CreationDate = ConvertTo-CreationIdentity $ProcessInfo.CreationDate
    $IdentityMatches = (
        [string]::Equals(
            $CommandLine,
            (ConvertTo-NormalizedCommandLine $RecordedCommandLine),
            [StringComparison]::Ordinal
        ) -and
        [string]::Equals(
            $CreationDate,
            $RecordedCreationDate,
            [StringComparison]::Ordinal
        )
    )
    $BelongsToProject = $CommandLine.IndexOf(
        $ProjectRoot,
        [StringComparison]::OrdinalIgnoreCase
    ) -ge 0
    if ($Service -eq "API") {
        $MatchesService = (
            $CommandLine -match "(?i)uvicorn" -and
            $CommandLine -match "latmove_tgn\.api\.app:create_app"
        )
        # A Python `-m uvicorn` worker records the interpreter and module
        # arguments, but not its working directory. Exact command-line and
        # creation-time identity still bind it to the process started here.
        $MatchesProject = $true
    }
    else {
        $MatchesService = (
            $CommandLine -match "(?i)next" -and
            $CommandLine -match "(?i)dashboard"
        )
        $MatchesProject = $BelongsToProject
    }
    return [pscustomobject]@{
        Service = $Service
        Status = if (
            $IdentityMatches -and $MatchesProject -and $MatchesService
        ) { "Owned" } else { "Foreign" }
        ProcessId = $RecordedId
        Process = $ProcessInfo
    }
}

$States = @(
    Get-RecordedProcessState -Service "API" `
        -PidPropertyName "api_pid" `
        -CommandLinePropertyName "api_command_line" `
        -CreationDatePropertyName "api_creation_date"
    Get-RecordedProcessState -Service "Dashboard" `
        -PidPropertyName "dashboard_pid" `
        -CommandLinePropertyName "dashboard_command_line" `
        -CreationDatePropertyName "dashboard_creation_date"
)
$Foreign = @($States | Where-Object { $_.Status -eq "Foreign" })
if ($Foreign.Count -gt 0) {
    $Descriptions = $Foreign | ForEach-Object {
        "$($_.Service) PID $($_.ProcessId)"
    }
    throw (
        "Recorded process identity does not match; recorded process does not belong " +
        "to this project/service: " +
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

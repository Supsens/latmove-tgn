#Requires -Version 5.1
[CmdletBinding()]
param(
    [string]$Config = "configs/paper.yaml",
    [switch]$ReuseArtifacts,
    [switch]$SkipDownload,
    [switch]$ForcePreprocess,
    [ValidateSet("mirror", "official-token")]
    [string]$DownloadSource = "mirror",
    [string]$RunRoot = "artifacts/runs",
    [string]$ResultsPath = "results"
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"
$ProjectRoot = $PSScriptRoot
$PreviousConfigEnvironment = [Environment]::GetEnvironmentVariable(
    "LATMOVE_CONFIG_PATH", "Process"
)

function Resolve-ProjectPath {
    param([Parameter(Mandatory = $true)][string]$Path)
    if ([System.IO.Path]::IsPathRooted($Path)) {
        return [System.IO.Path]::GetFullPath($Path)
    }
    return [System.IO.Path]::GetFullPath((Join-Path $ProjectRoot $Path))
}

function Assert-LastCommand {
    param([Parameter(Mandatory = $true)][string]$Description)
    if ($LASTEXITCODE -ne 0) {
        throw "$Description failed with exit code $LASTEXITCODE"
    }
}

function Assert-CommandAvailable {
    param([Parameter(Mandatory = $true)][string]$Name)
    if (-not (Get-Command $Name -ErrorAction SilentlyContinue)) {
        throw "Required command '$Name' is missing. See docs/troubleshooting.md."
    }
}

Push-Location $ProjectRoot
try {
    Write-Host "[1/7] Checking local prerequisites" -ForegroundColor Cyan
    Assert-CommandAvailable "uv"
    Assert-CommandAvailable "node"
    Assert-CommandAvailable "npm.cmd"

    $ConfigPath = Resolve-ProjectPath $Config
    $ResolvedRunRoot = Resolve-ProjectPath $RunRoot
    $ResolvedResultsPath = Resolve-ProjectPath $ResultsPath
    if (-not (Test-Path -LiteralPath $ConfigPath -PathType Leaf)) {
        throw "Configuration file not found: $ConfigPath"
    }
    $ConfigStem = [System.IO.Path]::GetFileNameWithoutExtension($ConfigPath)
    $ActiveRunSetManifest = Join-Path $ResolvedRunRoot "$ConfigStem-active-run-set.json"
    $DriveName = (Split-Path -Qualifier $ProjectRoot).TrimEnd(":")
    $FreeBytes = (Get-PSDrive -Name $DriveName).Free
    if ($FreeBytes -lt 5GB) {
        throw "Less than 5 GB free on project drive. Available: $([math]::Round($FreeBytes / 1GB, 2)) GB"
    }

    Write-Host "[2/7] Preparing project-local dependencies" -ForegroundColor Cyan
    $Python = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
    if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) {
        & uv sync --extra dev
        Assert-LastCommand "Python dependency installation"
    }
    if (-not (Test-Path -LiteralPath (Join-Path $ProjectRoot "dashboard\node_modules"))) {
        Push-Location (Join-Path $ProjectRoot "dashboard")
        try {
            & npm.cmd ci
            Assert-LastCommand "Dashboard dependency installation"
        }
        finally {
            Pop-Location
        }
    }

    [Environment]::SetEnvironmentVariable("LATMOVE_CONFIG_PATH", $ConfigPath, "Process")
    $DatasetJson = & $Python -c "import json,os; from pathlib import Path; from latmove_tgn.config import load_config; c=load_config(Path(os.environ['LATMOVE_CONFIG_PATH'])); print(json.dumps({'name':c.dataset.name,'auth':str(c.dataset.auth_path),'redteam':str(c.dataset.redteam_path),'processed':str(c.dataset.processed_dir)}))"
    Assert-LastCommand "Configuration inspection"
    $Dataset = $DatasetJson | ConvertFrom-Json
    $AuthPath = Resolve-ProjectPath ([string]$Dataset.auth)
    $RedteamPath = Resolve-ProjectPath ([string]$Dataset.redteam)
    $ProcessedPath = Resolve-ProjectPath ([string]$Dataset.processed)

    Write-Host "[3/7] Checking research data" -ForegroundColor Cyan
    if ([string]$Dataset.name -eq "lanl" -and (
            -not (Test-Path -LiteralPath $AuthPath -PathType Leaf) -or
            -not (Test-Path -LiteralPath $RedteamPath -PathType Leaf)
        )) {
        if ($SkipDownload) {
            throw "LANL archives are missing while -SkipDownload was selected."
        }
        & $Python "scripts/download_lanl.py" --source $DownloadSource --output-dir (Split-Path $AuthPath -Parent)
        Assert-LastCommand "LANL archive download"
    }

    Write-Host "[4/7] Preparing deterministic chronological features" -ForegroundColor Cyan
    $ProcessedArtifacts = @(
        (Join-Path $ProcessedPath "subset_manifest.json"),
        (Join-Path $ProcessedPath "train.parquet"),
        (Join-Path $ProcessedPath "validation.parquet"),
        (Join-Path $ProcessedPath "test.parquet")
    )
    $MissingProcessedArtifacts = @($ProcessedArtifacts | Where-Object {
        -not (Test-Path -LiteralPath $_ -PathType Leaf)
    })
    $ProcessedReady = $MissingProcessedArtifacts.Count -eq 0
    if ($ProcessedReady -and -not $ForcePreprocess) {
        & $Python "scripts/audit_dataset.py" --config $ConfigPath
        if ($LASTEXITCODE -ne 0) {
            Write-Host "Existing processed dataset failed audit; rebuilding it." -ForegroundColor Yellow
            $ProcessedReady = $false
        }
    }
    if ($ForcePreprocess -or -not $ProcessedReady) {
        & $Python "scripts/preprocess_lanl.py" --config $ConfigPath
        Assert-LastCommand "Dataset preprocessing"
        & $Python "scripts/audit_dataset.py" --config $ConfigPath
        Assert-LastCommand "Dataset audit"
    }
    else {
        Write-Host "Using existing deterministic processed dataset: $ProcessedPath"
    }

    Write-Host "[5/7] Creating or validating immutable experiment runs" -ForegroundColor Cyan
    if ($ReuseArtifacts) {
        if (-not (Test-Path -LiteralPath $ActiveRunSetManifest -PathType Leaf)) {
            throw "-ReuseArtifacts requires active run-set manifest: $ActiveRunSetManifest"
        }
        Write-Host "Reusing the active run set: $ActiveRunSetManifest"
    }
    else {
        & $Python "scripts/run_experiments.py" --config $ConfigPath --run-root $ResolvedRunRoot --run-set-manifest $ActiveRunSetManifest
        Assert-LastCommand "Experiment matrix"
    }

    Write-Host "[6/7] Rebuilding the complete paper-results directory" -ForegroundColor Cyan
    & $Python "scripts/build_results.py" --config $ConfigPath --run-root $ResolvedRunRoot --run-set-manifest $ActiveRunSetManifest --output $ResolvedResultsPath
    Assert-LastCommand "Results generation"

    Write-Host "[7/7] Validating result completeness and hashes" -ForegroundColor Cyan
    & $Python "scripts/build_results.py" --output $ResolvedResultsPath --validate-only
    Assert-LastCommand "Results validation"
    Write-Host "Complete. Results are ready at $ResolvedResultsPath" -ForegroundColor Green
}
finally {
    [Environment]::SetEnvironmentVariable(
        "LATMOVE_CONFIG_PATH", $PreviousConfigEnvironment, "Process"
    )
    Pop-Location
}

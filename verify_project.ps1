#Requires -Version 5.1
[CmdletBinding()]
param([switch]$SkipBrowserTests)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"
$ProjectRoot = $PSScriptRoot

function Assert-LastCommand {
    param([Parameter(Mandatory = $true)][string]$Description)
    if ($LASTEXITCODE -ne 0) {
        throw "$Description failed with exit code $LASTEXITCODE"
    }
}

Push-Location $ProjectRoot
try {
    $Python = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
    if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) {
        & uv sync --extra dev
        Assert-LastCommand "Python dependency installation"
    }
    Write-Host "[1/8] Python tests" -ForegroundColor Cyan
    & $Python -m pytest -q
    Assert-LastCommand "Python tests"
    Write-Host "[2/8] Python lint" -ForegroundColor Cyan
    & $Python -m ruff check src scripts tests
    Assert-LastCommand "Ruff"
    Write-Host "[3/8] Python types" -ForegroundColor Cyan
    & $Python -m mypy src scripts
    Assert-LastCommand "mypy"
    Write-Host "[4/8] Results hashes and completeness" -ForegroundColor Cyan
    & $Python "scripts/build_results.py" --output "results" --validate-only
    Assert-LastCommand "Results validation"

    Push-Location (Join-Path $ProjectRoot "dashboard")
    try {
        if (-not (Test-Path -LiteralPath "node_modules")) {
            & npm.cmd ci
            Assert-LastCommand "Dashboard dependency installation"
        }
        Write-Host "[5/8] Dashboard types and unit tests" -ForegroundColor Cyan
        & npm.cmd run typecheck
        Assert-LastCommand "Dashboard TypeScript"
        & npm.cmd run test -- --run
        Assert-LastCommand "Dashboard unit tests"
        Write-Host "[6/8] Dashboard production build" -ForegroundColor Cyan
        & npm.cmd run build
        Assert-LastCommand "Dashboard build"
        Write-Host "[7/8] Dependency audit" -ForegroundColor Cyan
        & npm.cmd audit --audit-level=high
        Assert-LastCommand "npm audit"
        Write-Host "[8/8] Real-browser replay test" -ForegroundColor Cyan
        if ($SkipBrowserTests) {
            Write-Host "Browser test explicitly skipped."
        }
        else {
            & npm.cmd run test:e2e
            Assert-LastCommand "Dashboard browser test"
        }
    }
    finally {
        Pop-Location
    }
    Write-Host "All requested verification gates passed." -ForegroundColor Green
}
finally {
    Pop-Location
}

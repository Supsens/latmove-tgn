[CmdletBinding()]
param(
    [Parameter(Mandatory)]
    [ValidateSet('Api', 'Dashboard', 'Replay')]
    [string] $Role,
    [string] $Bundle,
    [string] $Journal
)

$ErrorActionPreference = 'Stop'
$project = Split-Path -Parent $PSScriptRoot
$artifacts = Join-Path $project 'artifacts/windows-trained-prototype'
$api = 'http://127.0.0.1:8014'
$web = 'http://127.0.0.1:3004'

function Read-LocalToken([string] $Name, [string] $Prompt) {
    $existing = [Environment]::GetEnvironmentVariable($Name, 'Process')
    if (-not [string]::IsNullOrWhiteSpace($existing)) { return $existing }
    $secret = Read-Host -Prompt $Prompt -AsSecureString
    $address = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secret)
    try { return [Runtime.InteropServices.Marshal]::PtrToStringBSTR($address) }
    finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($address) }
}

switch ($Role) {
    'Api' {
        if (-not $Bundle) { $Bundle = Join-Path $artifacts 'bundle' }
        foreach ($name in @('bundle.json', 'model.pt', 'export-receipt.json')) {
            if (-not (Test-Path -LiteralPath (Join-Path $Bundle $name) -PathType Leaf)) {
                throw "The frozen bundle is incomplete: missing $name in $Bundle. See docs/phase2/local-trained-prototype.md."
            }
        }
        $bundleRoot = (Resolve-Path -LiteralPath $Bundle).Path
        if (-not $Journal) {
            $journalRoot = Join-Path $project '.build/phase2-windows-demo'
            New-Item -ItemType Directory -Path $journalRoot -Force | Out-Null
            $Journal = Join-Path $journalRoot ('manual-' + (Get-Date -Format 'yyyyMMdd-HHmmss-fff') + '.sqlite')
        }
        $journalPath = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Journal)
        $python = Join-Path $project '.venv/Scripts/python.exe'
        if (-not (Test-Path -LiteralPath $python -PathType Leaf)) { throw 'Project Python environment not installed.' }
        $read = Read-LocalToken 'LATMOVE_READ_TOKEN' 'Local dashboard read token'
        $write = Read-LocalToken 'LATMOVE_WRITE_TOKEN' 'Distinct local ingest token'
        if ([string]::IsNullOrWhiteSpace($read) -or [string]::IsNullOrWhiteSpace($write) -or $read -ceq $write) {
            throw 'Nonempty, distinct local reader and writer tokens are required.'
        }
        $settings = @{
            LATMOVE_BUNDLE = $bundleRoot; LATMOVE_JOURNAL = $journalPath
            LATMOVE_ENVIRONMENT = 'windows-trained-fixture'; LATMOVE_MODE = 'demonstration'
            LATMOVE_LATENESS_SECONDS = '2'; LATMOVE_CORS_ORIGINS = $web
            LATMOVE_READ_TOKEN = $read; LATMOVE_WRITE_TOKEN = $write
            OMP_NUM_THREADS = '1'; MKL_NUM_THREADS = '1'
        }
        $prior = @{}
        foreach ($name in $settings.Keys) {
            $prior[$name] = [Environment]::GetEnvironmentVariable($name, 'Process')
            [Environment]::SetEnvironmentVariable($name, $settings[$name], 'Process')
        }
        Push-Location -LiteralPath $project
        try {
            Write-Host "Trained replay API: $api; journal: $journalPath"
            & $python -m uvicorn latmove_tgn.api.live_app:create_app --factory --host 127.0.0.1 --port 8014 --workers 1 --timeout-graceful-shutdown 3
            if ($LASTEXITCODE -ne 0) { throw "Live API exited with code $LASTEXITCODE." }
        }
        finally {
            Pop-Location
            foreach ($name in $prior.Keys) {
                [Environment]::SetEnvironmentVariable($name, $prior[$name], 'Process')
            }
        }
    }
    'Dashboard' {
        $dashboard = Join-Path $project 'dashboard'
        if (-not (Test-Path -LiteralPath (Join-Path $dashboard '.next/BUILD_ID') -PathType Leaf)) {
            throw 'Run npm run build in dashboard before starting the production dashboard.'
        }
        Push-Location -LiteralPath $dashboard
        try {
            Write-Host "Trained replay dashboard: $web/live"
            & node 'node_modules/next/dist/bin/next' start --hostname 127.0.0.1 --port 3004
            if ($LASTEXITCODE -ne 0) { throw "Dashboard exited with code $LASTEXITCODE." }
        }
        finally { Pop-Location }
    }
    'Replay' {
        $fixture = Get-Content -Raw -LiteralPath (Join-Path $artifacts 'fixture.json') | ConvertFrom-Json
        $write = Read-LocalToken 'LATMOVE_WRITE_TOKEN' 'Local ingest token'
        if ([string]::IsNullOrWhiteSpace($write)) { throw 'Provide the local ingest token.' }
        $headers = @{ Authorization = "Bearer $write" }
        foreach ($event in $fixture) {
            Invoke-RestMethod -Uri "$api/live/events" -Method Post -ContentType 'application/json' `
                -Headers $headers -Body ($event | ConvertTo-Json -Compress)
        }
    }
}

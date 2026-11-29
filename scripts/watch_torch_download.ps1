$ErrorActionPreference = "Continue"
$tmp = "C:\Users\nitro\AppData\Local\uv\cache\.tmpRFHn3k"
$site = Join-Path (Resolve-Path ".").Path ".venv\Lib\site-packages\torch"
$targetBytes = 4.5GB
$fso = New-Object -ComObject Scripting.FileSystemObject

function Get-FolderBytes([string]$path) {
    if (-not (Test-Path $path)) { return [int64]0 }
    try { return [int64]$fso.GetFolder($path).Size } catch { return [int64]0 }
}

Write-Host "Watching CUDA PyTorch install (download + unpack). Ctrl+C stops the bar only."
Write-Host ""

while ($true) {
    $uv = Get-Process -Name uv -ErrorAction SilentlyContinue
    $bytes = [math]::Max((Get-FolderBytes $tmp), (Get-FolderBytes $site))
    $gb = $bytes / 1GB
    $pct = [math]::Min(99.9, [math]::Round(100.0 * $bytes / $targetBytes, 1))
    if (-not $uv) {
        $pct = if (Test-Path (Join-Path $site "__init__.py")) { 100.0 } else { $pct }
    }
    $filled = [int][math]::Floor($pct / 2)
    $bar = ("#" * $filled).PadRight(50, "-")
    $status = if ($uv) { "uv running" } else { "uv exited" }
    Write-Host ("[{0}] {1,5:N1}%   {2:N2} GB   {3}" -f $bar, $pct, $gb, $status)
    if (-not $uv) { break }
    Start-Sleep -Seconds 3
}

Write-Host ""
if (Test-Path (Join-Path $site "__init__.py")) {
    Write-Host "Install looks complete. Checking CUDA..."
    & .\.venv\Scripts\python.exe -c "import torch; print(torch.__version__); print('cuda', torch.cuda.is_available()); print(torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'no gpu')"
} else {
    Write-Host "uv stopped before torch landed in .venv. Re-run: uv pip install torch --index-url https://download.pytorch.org/whl/cu128"
}

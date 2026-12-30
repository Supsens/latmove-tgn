param([int]$Hours = 12)
$ErrorActionPreference = 'Stop'
Add-Type @'
using System;
using System.Runtime.InteropServices;
public static class StarNightPower {
  [StructLayout(LayoutKind.Sequential)]
  public struct Status { public byte AC, Flag, Percent, Saver; public uint Life, Full; }
  [DllImport("kernel32.dll")] public static extern uint SetThreadExecutionState(uint flags);
  [DllImport("kernel32.dll")] public static extern bool GetSystemPowerStatus(out Status status);
}
'@
$stopFile = Join-Path $PSScriptRoot 'stop-keep-awake'
$until = (Get-Date).AddHours($Hours)
try {
    while ((Get-Date) -lt $until -and -not (Test-Path -LiteralPath $stopFile)) {
        $powerState = New-Object StarNightPower+Status
        [void][StarNightPower]::GetSystemPowerStatus([ref]$powerState)
        if ($powerState.AC -eq 0 -and $powerState.Percent -le 15) { break }
        # Prevent idle system sleep; allow the display to turn off normally.
        [void][StarNightPower]::SetThreadExecutionState([uint32]2147483649)
        Start-Sleep -Seconds 30
    }
} finally {
    [void][StarNightPower]::SetThreadExecutionState([uint32]2147483648)
}

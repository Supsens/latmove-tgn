<#
Sends Windows logins to TRAIL. Run as administrator, because Windows protects the Security log.

  powershell -ExecutionPolicy Bypass -File trail-collector.ps1 -Url http://127.0.0.1:8070 -Token <token from Data sources>

Reads event 4624 (login) and 4625 (failed login) only. Changes nothing in Windows. Stop with Ctrl+C.
Best places to run it: a domain controller, or the computer that collects forwarded events (-Log ForwardedEvents).
#>
param(
  [string]$Url = 'http://127.0.0.1:8070',
  [Parameter(Mandatory = $true)][string]$Token,
  [string]$Log = 'Security',      # or ForwardedEvents
  [string]$File = '',             # read a saved .evtx file instead of the live log
  [int]$Days = 7,                 # history to send on the first run
  [int]$Every = 15,               # seconds between checks
  [switch]$Once                   # send once and stop
)
$ErrorActionPreference = 'Stop'
$keep = 'TargetUserName', 'TargetDomainName', 'LogonType', 'WorkstationName', 'IpAddress', 'AuthenticationPackageName'
$mark = Join-Path $PSScriptRoot ('.last-' + ($Log -replace '[^A-Za-z0-9]', '_') + '.txt')
$last = 0
if (-not $File -and (Test-Path $mark)) { $last = [long](Get-Content $mark -TotalCount 1) }

function Send-Batch($rows) {
  if ($rows.Count -eq 0) { return }
  $body = [Text.Encoding]::UTF8.GetBytes((ConvertTo-Json -InputObject $rows.ToArray() -Compress))
  $a = Invoke-RestMethod -Method Post -Uri "$Url/api/ingest" -Headers @{ Authorization = "Bearer $Token" } -ContentType 'application/json' -Body $body -TimeoutSec 120
  Write-Host ('{0:HH:mm:ss}  sent {1} events, {2} new logins between machines' -f (Get-Date), $a.received, $a.used)
}

function Read-Logins([long]$after) {
  $ids = '(EventID=4624 or EventID=4625)'
  if ($File) { $q = @{ Path = $File; FilterXPath = "*[System[$ids]]" } }
  elseif ($after -gt 0) { $q = @{ LogName = $Log; FilterXPath = "*[System[$ids and EventRecordID > $after]]" } }
  else { $q = @{ LogName = $Log; FilterXPath = "*[System[$ids and TimeCreated[timediff(@SystemTime) <= $([long]$Days * 86400000)]]]" } }
  try { Get-WinEvent @q -Oldest } catch { if ($_.FullyQualifiedErrorId -notlike 'NoMatchingEventsFound*') { throw } }
}

if (-not $File -and $Log -eq 'Security') {
  $me = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
  if (-not $me.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { Write-Host 'Please open PowerShell as administrator and run this again. Windows protects the Security log.' -ForegroundColor Yellow; exit 1 }
}
Write-Host "Sending logins from $(if ($File) { $File } else { $Log }) to $Url. Press Ctrl+C to stop."
while ($true) {
  try {
    $rows = New-Object Collections.Generic.List[object]; $top = $last
    Read-Logins $last | ForEach-Object {
      $x = [xml]$_.ToXml(); $r = [ordered]@{ EventID = $_.Id; TimeCreated = $_.TimeCreated.ToUniversalTime().ToString('o'); Computer = $_.MachineName }
      foreach ($d in $x.Event.EventData.Data) { if ($keep -contains $d.Name) { $r[$d.Name] = [string]$d.'#text' } }
      $rows.Add([pscustomobject]$r); if ($_.RecordId -gt $top) { $top = $_.RecordId }
      if ($rows.Count -ge 2000) { Send-Batch $rows; $rows.Clear() }
    }
    Send-Batch $rows
    if (-not $File -and $top -gt $last) { $last = $top; Set-Content -Path $mark -Value $last -Encoding ascii }   # saved only after TRAIL has the events
  }
  catch { Write-Host ('{0:HH:mm:ss}  {1} Trying again.' -f (Get-Date), $_.Exception.Message) -ForegroundColor Yellow; if ($Once -or $File) { exit 1 } }
  if ($Once -or $File) { break }
  Start-Sleep -Seconds $Every
}

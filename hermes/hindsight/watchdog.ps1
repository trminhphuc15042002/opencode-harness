# Hindsight watchdog v2: restart the daemon when /health keeps failing, including when the process is alive but stuck
# (asyncio Proactor on Windows can stop accepting on 127.0.0.1:9177 with WinError 64 while the process keeps running).
# Runs every 5 minutes from the scheduled task HindsightWatchdog.
$dir   = "$env:USERPROFILE\.hindsight"
$log   = "$dir\watchdog.log"
$state = "$dir\watchdog.state"
function Log([string]$m) { "$(Get-Date -Format s) $m" | Add-Content $log }
function Test-Health {
  for ($i = 0; $i -lt 3; $i++) {
    try { if ((Invoke-WebRequest -UseBasicParsing -TimeoutSec 20 http://127.0.0.1:9177/health).StatusCode -eq 200) { return $true } } catch {}
    Start-Sleep -Seconds 10
  }
  return $false
}
if (Test-Health) { if (Test-Path $state) { Remove-Item $state -Force }; exit 0 }

$procs = @(Get-CimInstance Win32_Process -Filter "Name='hindsight-api.exe'" -ErrorAction SilentlyContinue)
if ($procs.Count -gt 0) {
  $oldest = $procs | Sort-Object CreationDate | Select-Object -First 1
  $ageMin = ((Get-Date) - $oldest.CreationDate).TotalMinutes
  if ($ageMin -lt 8) { exit 0 }   # still loading models
  $fails = 1
  if (Test-Path $state) { $fails = [int](Get-Content $state -ErrorAction SilentlyContinue) + 1 }
  Set-Content $state $fails
  if ($fails -lt 2) { Log "unhealthy ($fails/2), process age $([int]$ageMin) min, waiting one more cycle"; exit 0 }
  Log "stuck: process alive $([int]$ageMin) min but /health failed $fails runs in a row, killing and restarting"
  $roots = @{}
  foreach ($p in $procs) {
    $root = $p.ProcessId; $cur = $p
    while ($cur) {
      $par = Get-CimInstance Win32_Process -Filter "ProcessId=$($cur.ParentProcessId)" -ErrorAction SilentlyContinue
      if ($par -and $par.Name -match '^(uv|uvx)\.exe$') { $root = $par.ProcessId; $cur = $par } else { $cur = $null }
    }
    $roots[$root] = $true
  }
  foreach ($r in $roots.Keys) { & taskkill.exe /PID $r /T /F | Out-Null }
  Start-Sleep -Seconds 5
  Remove-Item $state -Force -ErrorAction SilentlyContinue
} else {
  # No hindsight-api.exe yet, but uvx/hindsight-embed may still be launching one (slow starts take >2 min).
  # Starting a second daemon makes two APIs share one embedded Postgres; one exiting stops it under the other.
  $starting = @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object {
    $_.Name -match '^(hindsight-embed|uvx|uv)\.exe$' -and $_.CommandLine -match 'hindsight' -and
    $_.CreationDate -gt (Get-Date).AddMinutes(-10) })
  if ($starting.Count -gt 0) { exit 0 }
  Remove-Item $state -Force -ErrorAction SilentlyContinue
}
Log "daemon down, starting"
Start-Process -WindowStyle Hidden -FilePath "$env:USERPROFILE\.local\bin\uvx.exe" -ArgumentList 'hindsight-embed','daemon','--profile','hermes','start'
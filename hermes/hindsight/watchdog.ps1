# Hindsight watchdog v4: restart the daemon when /health fails, including when the process is alive but stuck
# (asyncio Proactor on Windows can stop accepting on 127.0.0.1:9177 with WinError 64 while the process keeps running).
# Runs every 2 minutes from the scheduled task HindsightWatchdog.
# v3 (2026-11-27): one failed health check is enough (was 2 cycles), the model-init grace is 16 min
# (HINDSIGHT_API_MODEL_INIT_TIMEOUT is 900s), and the previous daemon log is copied to hermes.log.prev
# before each start because the launcher truncates hermes.log on every start.
# v4 (2026-12-03): the 16-min grace now only applies while the daemon is really loading models. Once its log
# says "Application startup complete" the grace is over, so a daemon that lost embedded postgres to sleep is
# replaced on the next cycle instead of after 16 min (2026-12-03: postgres killed 13:38:49, health only
# recovered 14:44). After a kill the script also waits for postgres and port 5432 to be released, because
# starting before that fails with ConnectionRefused (14:37:20 and 14:43:11 on 2026-12-03).
# v5 (2026-12-08): the "startup complete" marker only counts after the last "Started server process" line
# (hermes.log is appended, so old markers made v4 kill daemons mid-start), and Start-Daemon raises
# HINDSIGHT_EMBED_DAEMON_STARTUP_TIMEOUT to 900s (the 180s default killed starts that re-installed packages).
# v6 (2026-12-09): the marker's "Started server process [PID]" must belong to the running hindsight-api.exe
# process tree; v5 still killed a start at 09:16 because that line was not yet flushed and an old one matched.
# v7 (2026-12-27): the daemon runs from the fixed install in ~/.hindsight/runtime instead of uvx, which built a new
# ~1.9 GB copy in the uv cache on many starts. From there the API process is pythonw.exe (command line
# "hindsight_api.main"), not hindsight-api.exe, so Get-ApiProcs matches both.
# Upgrade: change the pins in E:/config_harmess/hermes/hindsight/runtime-requirements.txt, stop the daemon, then run
# uv pip install --python ~/.hindsight/runtime/Scripts/python.exe -r <that file>.
# -DryRun logs the decision and changes nothing.
param([switch]$DryRun)
$dir   = "$env:USERPROFILE\.hindsight"
$log   = "$dir\watchdog.log"
$state = "$dir\watchdog.state"
$dlog  = "$dir\profiles\hermes.log"
$dbPort = 5432
$dbInstance = 'hindsight-embed-hermes'
function Log([string]$m) { "$(Get-Date -Format s) $m" | Add-Content $log }
$embed = "$dir\runtime\Scripts\hindsight-embed.exe"
function Get-ApiProcs {
  @(Get-CimInstance Win32_Process -Filter "Name='hindsight-api.exe' OR Name='pythonw.exe'" -ErrorAction SilentlyContinue |
    Where-Object { $_.Name -eq 'hindsight-api.exe' -or $_.CommandLine -match 'hindsight_api\.main' })
}
function Get-Health {
  try {
    $r = Invoke-WebRequest -UseBasicParsing -TimeoutSec 20 http://127.0.0.1:9177/health
    if ($r.StatusCode -ne 200) { return "http $($r.StatusCode)" }
    if ($r.Content -notmatch '"database"\s*:\s*"connected"') { return "database not connected" }
    return "ok"
  } catch { return "down" }
}
function Test-StartupComplete([int[]]$apiPids) {
  # v6: hermes.log is appended to (not truncated), and uvicorn's "Started server process [PID]" line reaches it
  # seconds late (buffered stdout), so the last such line can still be an old run's. Only trust the line whose
  # PID is a descendant of the running hindsight-api.exe, then a "startup complete" after it, not "failed".
  if (-not (Test-Path $dlog)) { return $false }
  $all = @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue)
  $tree = @{}; foreach ($p in $apiPids) { $tree[[int]$p] = $true }
  do {
    $added = 0
    foreach ($p in $all) { if ($tree.ContainsKey([int]$p.ParentProcessId) -and -not $tree.ContainsKey([int]$p.ProcessId)) { $tree[[int]$p.ProcessId] = $true; $added++ } }
  } while ($added -gt 0)
  $hits = @(Select-String -Path $dlog -Pattern 'Started server process|Application startup complete|Application startup failed')
  $last = $hits | Where-Object { $_.Line -match 'Started server process \[(\d+)\]' -and $tree.ContainsKey([int]$Matches[1]) } | Select-Object -Last 1
  if (-not $last) { return $false }
  $after = @($hits | Where-Object { $_.LineNumber -gt $last.LineNumber })
  if ($after | Where-Object { $_.Line -match 'startup failed' }) { return $false }
  return [bool]($after | Where-Object { $_.Line -match 'startup complete' })
}
function Save-OldLog {
  if (Test-Path $dlog) {
    try {
      Copy-Item $dlog "$dlog.prev" -Force
      $tail = (Get-Content "$dlog.prev" -Tail 5 -ErrorAction SilentlyContinue) -join ' | '
      if ($tail) { Log ("previous daemon log tail: " + $tail) }
    } catch { Log "could not copy previous daemon log: $($_.Exception.Message)" }
  }
}
function Wait-PostgresReleased([int]$seconds) {
  # A killed daemon leaves embedded postgres and its instance.json lock behind for a moment; starting during
  # that window makes the new daemon exit on ConnectionRefused to 127.0.0.1:5432.
  $deadline = (Get-Date).AddSeconds($seconds)
  while ((Get-Date) -lt $deadline) {
    $listening = @(Get-NetTCPConnection -LocalPort $dbPort -State Listen -ErrorAction SilentlyContinue)
    # Postgres children never carry the instance path, only the postmaster does, and it is the one that holds the lock.
    $mine = @(Get-CimInstance Win32_Process -Filter "Name='postgres.exe'" -ErrorAction SilentlyContinue |
      Where-Object { $_.CommandLine -match [regex]::Escape($dbInstance) })
    if ($listening.Count -eq 0 -and $mine.Count -eq 0) { return $true }
    Start-Sleep -Seconds 3
  }
  return $false
}
function Start-Daemon {
  Save-OldLog
  Log "daemon down, starting"
  if (-not (Test-Path $embed)) { Log "cannot start: $embed is missing, run E:\config_harmess\hermes\hindsight\install-watchdog.ps1"; return }
  # v5 (2026-12-08): hindsight-embed kills its own daemon after HINDSIGHT_EMBED_DAEMON_STARTUP_TIMEOUT (default
  # 180s), counted from the launch. Match the 15-min
  # model-init budget so a slow start is not killed.
  $env:HINDSIGHT_EMBED_DAEMON_STARTUP_TIMEOUT = '900'
  # The API runs on the base pythonw.exe, so its text2date child process only finds the packages through PYTHONPATH.
  $env:PYTHONPATH = "$dir\runtime\Lib\site-packages"
  Start-Process -WindowStyle Hidden -FilePath $embed -ArgumentList 'daemon','--profile','hermes','start'
}
$health = Get-Health
if ($health -eq "ok") { if (Test-Path $state) { Remove-Item $state -Force }; exit 0 }

$procs = @(Get-ApiProcs)
if ($procs.Count -gt 0) {
  $oldest = $procs | Sort-Object CreationDate | Select-Object -First 1
  $ageMin = ((Get-Date) - $oldest.CreationDate).TotalMinutes
  $loaded = ($ageMin -ge 1) -and (Test-StartupComplete @($procs | ForEach-Object { [int]$_.ProcessId }))
  if (-not $loaded -and $ageMin -lt 16) { exit 0 }   # still loading models; the init budget is 15 min
  if ($loaded) { $reason = "/health failed ($health) although the daemon finished starting $([int]$ageMin) min ago" }
  else { $reason = "stuck: process alive $([int]$ageMin) min but /health failed" }
  if ($DryRun) { Log "dryrun: would restart - $reason"; exit 0 }
  Log "$reason, killing and restarting"
  $roots = @{}
  foreach ($p in $procs) {
    $root = $p.ProcessId; $cur = $p
    while ($cur) {
      $par = Get-CimInstance Win32_Process -Filter "ProcessId=$($cur.ParentProcessId)" -ErrorAction SilentlyContinue
      if ($par -and $par.Name -match '^(uv|uvx)\.exe$') { $root = $par.ProcessId; $cur = $par } else { $cur = $null }
    }
    $roots[$root] = $true
  }
  Save-OldLog
  foreach ($r in $roots.Keys) { & taskkill.exe /PID $r /T /F | Out-Null }
  Start-Sleep -Seconds 5
  if (-not (Wait-PostgresReleased 90)) { Log "postgres still holding port $dbPort after 90s; starting anyway" }
  Remove-Item $state -Force -ErrorAction SilentlyContinue
  if ($DryRun) { exit 0 }
  Start-Daemon
  exit 0
}

# No API process yet, but hindsight-embed may still be launching one (a start can take >2 min).
# Starting a second daemon makes two APIs share one embedded Postgres; one exiting stops it under the other.
$starting = @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object {
  $_.Name -match '^(hindsight-embed|uvx|uv)\.exe$' -and $_.CommandLine -match 'hindsight' -and
  $_.CreationDate -gt (Get-Date).AddMinutes(-14) })
if ($starting.Count -gt 0) { exit 0 }
Remove-Item $state -Force -ErrorAction SilentlyContinue
if ($DryRun) { Log "dryrun: would start (no daemon process)"; exit 0 }
Start-Daemon

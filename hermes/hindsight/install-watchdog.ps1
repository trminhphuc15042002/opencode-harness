# Install the Hindsight watchdog: builds the fixed daemon install ~/.hindsight/runtime and the daemon profile
# if they are missing, copies watchdog.ps1 to ~/.hindsight and registers the scheduled task
# HindsightWatchdog (at logon, every 2 minutes, and 30 s after resume from sleep). Run on a new machine
# or after changing watchdog.ps1:
#   powershell -ExecutionPolicy Bypass -File E:\config_harmess\hermes\hindsight\install-watchdog.ps1
# Optional: add -NoSleepOnAC to also stop the PC from sleeping while plugged in (sleep kills the
# embedded Postgres; the watchdog restarts the daemon afterwards, but that takes a few minutes).
# Needs uv (winget install astral-sh.uv). -BuildOnly stops before the scheduled task.
param([switch]$NoSleepOnAC, [switch]$BuildOnly)
$ErrorActionPreference = 'Stop'
$dir = Join-Path $env:USERPROFILE '.hindsight'
New-Item -ItemType Directory -Force $dir | Out-Null
Copy-Item (Join-Path $PSScriptRoot 'watchdog.ps1') (Join-Path $dir 'watchdog.ps1') -Force

# The daemon runs from this install, not from uvx: uvx kept adding ~1.9 GB copies to the uv cache.
$runtime = Join-Path $dir 'runtime'
$done = Join-Path $runtime 'install-complete'   # written last, so an interrupted build is redone
if (-not (Test-Path $done)) {
  $uv = (Get-Command uv.exe -ErrorAction SilentlyContinue | Select-Object -First 1).Source
  if (-not $uv) { $uv = Join-Path $env:USERPROFILE '.local\bin\uv.exe' }
  if (-not (Test-Path $uv)) { throw 'uv not found. Run: winget install astral-sh.uv, open a new terminal and rerun this script.' }
  & $uv venv --python 3.12 --clear $runtime
  if ($LASTEXITCODE -ne 0) { throw "uv venv failed ($LASTEXITCODE)" }
  & $uv pip install --python (Join-Path $runtime 'Scripts\python.exe') --only-binary lxml -r (Join-Path $PSScriptRoot 'runtime-requirements.txt')
  if ($LASTEXITCODE -ne 0) { throw "uv pip install failed ($LASTEXITCODE)" }
  New-Item -ItemType File $done | Out-Null
}

# Without the daemon profile no LLM provider is set and every start fails. An existing profile is kept.
if (-not (Test-Path (Join-Path $dir 'profiles\hermes.env'))) {
  & (Join-Path $runtime 'Scripts\python.exe') (Join-Path $PSScriptRoot '..\hindsight_setup.py') configure
  if ($LASTEXITCODE -ne 0) { throw "hindsight_setup.py configure failed ($LASTEXITCODE)" }
}
if ($BuildOnly) { return }

# conhost --headless: no console window, and the daemon it starts is not tied to any terminal.
$act = New-ScheduledTaskAction -Execute "$env:WINDIR\System32\conhost.exe" `
  -Argument "--headless powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$dir\watchdog.ps1`""
$logon  = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$repeat = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 2)
$set = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
  -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 10)
Register-ScheduledTask -TaskName HindsightWatchdog -Action $act -Trigger $logon,$repeat -Settings $set -Force | Out-Null

# Also run 30 s after the machine resumes from sleep (Power-Troubleshooter event 1).
$cls = Get-CimClass -Namespace Root/Microsoft/Windows/TaskScheduler -ClassName MSFT_TaskEventTrigger
$ev = New-CimInstance -CimClass $cls -ClientOnly
$ev.Enabled = $true
$ev.Delay = 'PT30S'
$ev.Subscription = '<QueryList><Query Id="0" Path="System"><Select Path="System">*[System[Provider[@Name=''Microsoft-Windows-Power-Troubleshooter''] and EventID=1]]</Select></Query></QueryList>'
$task = Get-ScheduledTask HindsightWatchdog
$task.Triggers = @($task.Triggers) + $ev
Set-ScheduledTask -InputObject $task | Out-Null

if ($NoSleepOnAC) { powercfg /change standby-timeout-ac 0; powercfg /change hibernate-timeout-ac 0 }
Get-ScheduledTask HindsightWatchdog | Select-Object TaskName, State

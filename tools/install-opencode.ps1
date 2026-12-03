# Set up OpenCode on a new machine from this repo.
# Usage: clone the repo, then run:  powershell -NoProfile -ExecutionPolicy Bypass -File <repo>\tools\install-opencode.ps1 [-DryRun]
# -DryRun prints what would change and writes nothing. Safe to run again: existing links are kept (a link that points
# somewhere else only gets a warning), config files are backed up as *.pre-install before they are overwritten.
# Prerequisites: opencode, node/npm, Claude CLI (`claude`), OpenChamber. Skills are vendored in <repo>\skills (no clone).
param([switch]$DryRun)
$ErrorActionPreference = 'Stop'
$live = Join-Path $env:USERPROFILE '.config\opencode'
$repo = Split-Path $PSScriptRoot -Parent

function Step([string]$what, [scriptblock]$do) {
  if ($DryRun) { "dryrun  $what" } else { & $do }
}

# 0. Prerequisites: stop with the full list instead of failing half way through.
$missing = @()
if (-not (Get-Command npm -ErrorAction SilentlyContinue)) { $missing += 'npm (install Node.js LTS)' }
foreach ($rel in 'agents', 'skills', 'commands', 'plugins', 'opencode\opencode.json', 'opencode\opencode.jsonc', 'opencode\cli.json', 'opencode\package.json', 'rules\global-AGENTS.md') {
  if (-not (Test-Path (Join-Path $repo $rel))) { $missing += "repo path $rel (is $repo a complete clone?)" }
}
if ($missing.Count -gt 0) {
  throw ("Cannot install, missing:`n  - " + ($missing -join "`n  - "))
}
Step "create $live" { New-Item -ItemType Directory -Force $live | Out-Null }

# 1. Folder junctions: live -> repo. The skills junction is recursive for OpenCode, so skills\volt\<pack> is found too.
$links = @{ 'agent' = 'agents'; 'skills' = 'skills'; 'commands' = 'commands'; 'plugins' = 'plugins' }
foreach ($name in $links.Keys) {
  $path = Join-Path $live $name; $target = Join-Path $repo $links[$name]
  $item = Get-Item $path -Force -ErrorAction SilentlyContinue
  if ($item -and $item.LinkType -eq 'Junction') {
    if (@($item.Target) -contains $target) { "ok      $name (junction exists)"; continue }
    "warn    $name junction points to $($item.Target), not $target; left as is (delete the junction and rerun to repoint it)"
    continue
  }
  if ($item) {
    $old = "$path.pre-install-$(Get-Date -Format yyyyMMddHHmmss)"
    Step "move existing $name -> $old" { Rename-Item $path $old; "moved   existing $name -> $old" }
  }
  Step "link $name -> $target" { New-Item -ItemType Junction -Path $path -Target $target | Out-Null; "linked  $name -> $target" }
}

# 2. Config files (copies; Windows file symlinks need admin)
foreach ($f in 'opencode.json', 'opencode.jsonc', 'cli.json', 'package.json') {
  $dst = Join-Path $live $f
  Step "copy opencode\$f -> $dst (backup $f.pre-install if present)" {
    if (Test-Path $dst) { Copy-Item $dst "$dst.pre-install" -Force }
    Copy-Item (Join-Path $repo "opencode\$f") $dst -Force
    "copied  $f"
  }
}
# AGENTS.md is the one config file kept as a symlink so rules/global-AGENTS.md is the single
# source (OpenCode and Claude Code both read it). A file symlink needs admin or Developer Mode.
$agentsLive = Join-Path $live 'AGENTS.md'
$agentsRepo = Join-Path $repo 'rules\global-AGENTS.md'
Step "link AGENTS.md -> $agentsRepo (copy if no symlink permission)" {
  if (Test-Path $agentsLive) { Copy-Item $agentsLive "$agentsLive.pre-install" -Force; Remove-Item $agentsLive -Force }
  try {
    New-Item -ItemType SymbolicLink -Path $agentsLive -Target $agentsRepo -ErrorAction Stop | Out-Null
    "linked  AGENTS.md -> $agentsRepo"
  } catch {
    Copy-Item $agentsRepo $agentsLive -Force
    "copied  AGENTS.md (no symlink permission; rerun elevated to link it)"
  }
}

# 3. Plugin dependencies (superpowers = the external skills listed in skills\external-skills.json; Claude Code links to the same copy via tools\sync_claude_code.py, @opencode-ai/plugin, ...)
Step "npm install in $live" {
  Push-Location $live
  try { npm install; if ($LASTEXITCODE -ne 0) { throw "npm install failed with exit code $LASTEXITCODE" } } finally { Pop-Location }
}

# 4. Skills are vendored in the repo; check they are all there instead of cloning anything.
$skillsDir = Join-Path $repo 'skills'
$bad = @(Get-ChildItem $skillsDir -Directory | Where-Object { $_.Name -ne 'volt' -and -not (Test-Path (Join-Path $_.FullName 'SKILL.md')) } | ForEach-Object { $_.Name })
if ($bad.Count -gt 0) { throw "skills without SKILL.md: $($bad -join ', '). Restore them from git (git checkout -- skills)." }
$voltDir = Join-Path $skillsDir 'volt'
$manifestPath = Join-Path $skillsDir 'volt.upstream.json'
if (-not (Test-Path $manifestPath)) { throw "Missing $manifestPath; restore it from git (git checkout -- skills/volt.upstream.json)." }
$manifest = Get-Content -Raw -Encoding UTF8 $manifestPath | ConvertFrom-Json
$absent = @($manifest.packs.PSObject.Properties | Where-Object { $_.Value.status -eq 'pinned' -and -not (Test-Path (Join-Path $voltDir "$($_.Name)\SKILL.md")) } | ForEach-Object { $_.Name })
$unresolved = @($manifest.packs.PSObject.Properties | Where-Object { $_.Value.status -ne 'pinned' } | ForEach-Object { $_.Name })
if ($absent.Count -gt 0) {
  "warn    volt packs missing: $($absent -join ', '); run: powershell -NoProfile -ExecutionPolicy Bypass -File $voltDir\download-all.ps1"
} else {
  "ok      skills vendored (all pinned volt packs present)"
}
if ($unresolved.Count -gt 0) { "note    volt packs with no pinned source (never re-fetched): $($unresolved -join ', ')" }

@"

Manual steps left:
  1. Log in to Claude CLI:  claude   (then /login). Agents use provider claude-code via plugin @openchamber/opencode-claude.
  2. Check paths in opencode.json MCP section (E:\opendesign\node24\..., C:\Users\trmin\.local\bin\skillspector.exe) exist on this machine.
  3. Claude Code (optional): python $repo\tools\sync_claude_code.py   (links each skill one by one into ~/.claude/skills; volt packs are not linked)
  4. Restart OpenCode / OpenChamber, then:  opencode run --agent worker-low "Reply OK"
"@

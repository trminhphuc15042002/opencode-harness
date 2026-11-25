# Copy live OpenCode config files into the repo (run before committing config changes).
# Folders agent/, skills/, commands/, plugins/ are junctions into this repo and need no sync.
# service.json is excluded on purpose: it holds the local server password.
$ErrorActionPreference = 'Stop'
$live = Join-Path $env:USERPROFILE '.config\opencode'
$repo = Split-Path $PSScriptRoot -Parent
$dest = Join-Path $repo 'opencode'
New-Item -ItemType Directory -Force $dest | Out-Null

foreach ($f in 'opencode.json', 'opencode.jsonc', 'cli.json', 'package.json') {
  Copy-Item (Join-Path $live $f) (Join-Path $dest $f) -Force
  "synced $f"
}
$agentsLive = Join-Path $live 'AGENTS.md'
if ((Get-Item $agentsLive -Force).LinkType -eq 'SymbolicLink') {
  "skipped AGENTS.md (live file is a symlink to rules\global-AGENTS.md; edit the repo file)"
} else {
  Copy-Item $agentsLive (Join-Path $repo 'rules\global-AGENTS.md') -Force
  "synced AGENTS.md -> rules\global-AGENTS.md"
}

$hits = Select-String -Path (Join-Path $dest '*.json*') -Pattern '(?i)"(apiKey|password|token|secret)"\s*:\s*"[^"]+"'
if ($hits) { $hits | ForEach-Object { "WARNING possible secret: $($_.Filename):$($_.LineNumber)" }; exit 1 }

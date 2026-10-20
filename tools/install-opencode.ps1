# Set up OpenCode on a new machine from this repo.
# Usage: clone the repo to E:\config_harmess, then run:  powershell -ExecutionPolicy Bypass -File E:\config_harmess\tools\install-opencode.ps1
# Prerequisites: opencode, node/npm, git, Claude CLI (`claude`), OpenChamber.
$ErrorActionPreference = 'Stop'
$live = Join-Path $env:USERPROFILE '.config\opencode'
$repo = Split-Path $PSScriptRoot -Parent
New-Item -ItemType Directory -Force $live | Out-Null

# 1. Folder junctions: live -> repo
$links = @{ 'agent' = 'agents'; 'skills' = 'skills'; 'commands' = 'commands'; 'plugins' = 'plugins' }
foreach ($name in $links.Keys) {
  $path = Join-Path $live $name; $target = Join-Path $repo $links[$name]
  $item = Get-Item $path -Force -ErrorAction SilentlyContinue
  if ($item -and $item.LinkType -eq 'Junction') { "ok      $name (junction exists)"; continue }
  if ($item) { $old = "$path.pre-install-$(Get-Date -Format yyyyMMddHHmmss)"; Rename-Item $path $old; "moved   existing $name -> $old" }
  New-Item -ItemType Junction -Path $path -Target $target | Out-Null
  "linked  $name -> $target"
}

# 2. Config files (copies; Windows file symlinks need admin)
foreach ($f in 'opencode.json', 'opencode.jsonc', 'cli.json', 'package.json') {
  $dst = Join-Path $live $f
  if (Test-Path $dst) { Copy-Item $dst "$dst.pre-install" -Force }
  Copy-Item (Join-Path $repo "opencode\$f") $dst -Force
  "copied  $f"
}
Copy-Item (Join-Path $repo 'rules\global-AGENTS.md') (Join-Path $live 'AGENTS.md') -Force
"copied  AGENTS.md"

# 3. Plugin dependencies (superpowers, @opencode-ai/plugin, ...)
Push-Location $live; npm install; Pop-Location

# 4. Third-party skill clone (gitignored in this repo)
$pony = Join-Path $repo 'skills\ponytail'
if (-not (Test-Path $pony)) { git clone https://github.com/DietrichGebert/ponytail.git $pony }

@'

Manual steps left:
  1. Log in to Claude CLI:  claude   (then /login). Agents use provider `claude-code` via plugin @openchamber/opencode-claude.
  2. Log in other providers if used:  opencode auth login  (openai / xai for agent `matt`).
  3. Check paths in opencode.json MCP section (E:\opendesign\node24\..., C:\Users\trmin\.local\bin\skillspector.exe) exist on this machine.
  4. Restart OpenCode / OpenChamber, then:  opencode run --agent worker-low "Reply OK"
'@

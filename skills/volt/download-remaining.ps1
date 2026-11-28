# Fetch only the volt packs that are not on disk yet. Same list and rules as download-all.ps1 (it holds the single pack list).
# Usage: powershell -NoProfile -ExecutionPolicy Bypass -File <repo>\skills\volt\download-remaining.ps1 [-DryRun]
param([switch]$DryRun)
$ErrorActionPreference = 'Stop'
& (Join-Path $PSScriptRoot 'download-all.ps1') -OnlyMissing -DryRun:$DryRun
exit $LASTEXITCODE

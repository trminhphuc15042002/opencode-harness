# Fetch the volt skill packs into this directory (skills\volt, inside the repo; OpenCode reaches it through the skills junction).
# Usage: powershell -NoProfile -ExecutionPolicy Bypass -File <repo>\skills\volt\download-all.ps1 [-DryRun] [-OnlyMissing]
# -DryRun prints the plan and writes nothing. -OnlyMissing skips packs that already have a SKILL.md.
# Each pack is downloaded to a temp file first, so a failed download never replaces an existing SKILL.md.
param([switch]$DryRun, [switch]$OnlyMissing)
$ErrorActionPreference = 'Stop'
$base = $PSScriptRoot
if ((Split-Path (Split-Path $base -Parent) -Leaf) -ne 'skills') { throw "Expected this script inside <repo>\skills\volt, found it in $base" }

$skills = @(
    @{ Name = "aspnet-core"; Url = "https://raw.githubusercontent.com/openai/agent-skills/main/skills/aspnet-core/SKILL.md" }
    @{ Name = "sentry-nextjs-sdk"; Url = "https://raw.githubusercontent.com/getsentry/sentry-agent-skills/main/skills/sentry-nextjs-sdk/SKILL.md" }
    @{ Name = "supabase-postgres-best-practices"; Url = "https://raw.githubusercontent.com/supabase/agent-skills/main/skills/supabase-postgres-best-practices/SKILL.md" }
    @{ Name = "cloudflare"; Url = "https://raw.githubusercontent.com/cloudflare/agent-skills/main/skills/cloudflare/SKILL.md" }
    @{ Name = "auth0-aspnetcore-api"; Url = "https://raw.githubusercontent.com/auth0/agent-skills/main/plugins/auth0/skills/auth0-aspnetcore-api/SKILL.md" }
    @{ Name = "auth0-nextjs"; Url = "https://raw.githubusercontent.com/auth0/agent-skills/main/plugins/auth0/skills/auth0-nextjs/SKILL.md" }
    @{ Name = "codeql"; Url = "https://raw.githubusercontent.com/trailofbits/skills/main/plugins/static-analysis/skills/codeql/SKILL.md" }
    @{ Name = "sarif-parsing"; Url = "https://raw.githubusercontent.com/trailofbits/skills/main/plugins/static-analysis/skills/sarif-parsing/SKILL.md" }
    @{ Name = "next-cache-components-adoption"; Url = "https://raw.githubusercontent.com/vercel/next.js/canary/skills/next-cache-components-adoption/SKILL.md" }
    @{ Name = "next-cache-components-optimizer"; Url = "https://raw.githubusercontent.com/vercel/next.js/canary/skills/next-cache-components-optimizer/SKILL.md" }
    @{ Name = "next-dev-loop"; Url = "https://raw.githubusercontent.com/vercel/next.js/canary/skills/next-dev-loop/SKILL.md" }
    @{ Name = "azure-verified-modules"; Url = "https://raw.githubusercontent.com/hashicorp/agent-skills/main/terraform/code-generation/skills/azure-verified-modules/SKILL.md" }
)

$ok = 0; $skip = 0; $fail = 0
foreach ($skill in $skills) {
    $dir = Join-Path $base $skill.Name
    $file = Join-Path $dir "SKILL.md"
    if ($OnlyMissing -and (Test-Path $file)) { Write-Host "  EXISTS: $($skill.Name)"; $skip++; continue }
    if ($DryRun) { Write-Host "  DRYRUN: $($skill.Name) <- $($skill.Url)"; $skip++; continue }
    $tmp = Join-Path ([System.IO.Path]::GetTempPath()) ("volt-" + [guid]::NewGuid().ToString('N') + ".md")
    try {
        Invoke-WebRequest -Uri $skill.Url -OutFile $tmp -UseBasicParsing
        if ((Get-Item $tmp).Length -eq 0) { throw "empty download" }
        if (!(Test-Path $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
        Move-Item $tmp $file -Force
        Write-Host "  OK: $($skill.Name)"
        $ok++
    } catch {
        Write-Host "  FAIL: $($skill.Name) - $_"
        $fail++
    } finally {
        if (Test-Path $tmp) { Remove-Item $tmp -Force }
    }
}

Write-Host "`nResult: $ok OK, $skip skipped, $fail failed (total $($skills.Count))"
if ($fail -gt 0) { exit 1 }

$base = "$env:USERPROFILE\.config\opencode\skills\volt"

$skills = @(
    @{ Name = "auth0-aspnetcore-api"; Url = "https://raw.githubusercontent.com/auth0/agent-skills/main/plugins/auth0/skills/auth0-aspnetcore-api/SKILL.md" }
    @{ Name = "auth0-nextjs"; Url = "https://raw.githubusercontent.com/auth0/agent-skills/main/plugins/auth0/skills/auth0-nextjs/SKILL.md" }
    @{ Name = "codeql"; Url = "https://raw.githubusercontent.com/trailofbits/skills/main/plugins/static-analysis/skills/codeql/SKILL.md" }
    @{ Name = "semgrep"; Url = "https://raw.githubusercontent.com/trailofbits/skills/main/plugins/static-analysis/skills/semgrep/SKILL.md" }
    @{ Name = "sarif-parsing"; Url = "https://raw.githubusercontent.com/trailofbits/skills/main/plugins/static-analysis/skills/sarif-parsing/SKILL.md" }
    @{ Name = "next-cache-components-adoption"; Url = "https://raw.githubusercontent.com/vercel/next.js/canary/skills/next-cache-components-adoption/SKILL.md" }
    @{ Name = "next-cache-components-optimizer"; Url = "https://raw.githubusercontent.com/vercel/next.js/canary/skills/next-cache-components-optimizer/SKILL.md" }
    @{ Name = "next-dev-loop"; Url = "https://raw.githubusercontent.com/vercel/next.js/canary/skills/next-dev-loop/SKILL.md" }
    @{ Name = "azure-verified-modules"; Url = "https://raw.githubusercontent.com/hashicorp/agent-skills/main/terraform/code-generation/skills/azure-verified-modules/SKILL.md" }
)

foreach ($skill in $skills) {
    $dir = Join-Path $base $skill.Name
    $file = Join-Path $dir "SKILL.md"
    if (!(Test-Path $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
    if (!(Test-Path $file)) {
        try {
            Invoke-WebRequest -Uri $skill.Url -OutFile $file -UseBasicParsing
            Write-Host "  OK: $($skill.Name)"
        } catch {
            Write-Host "  FAIL: $($skill.Name) - $_"
        }
    } else { Write-Host "  EXISTS: $($skill.Name)" }
}

Write-Host "`nDone! Downloaded $($skills.Count) skills"

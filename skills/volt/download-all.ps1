$base = "$env:USERPROFILE\.config\opencode\skills\volt"

$skills = @(
    # Microsoft Azure
    @{ Name = "azure-identity-dotnet"; Url = "https://raw.githubusercontent.com/Azure/azure-skills/main/skills/azure-identity-dotnet/SKILL.md" }
    @{ Name = "azure-ai-openai-dotnet"; Url = "https://raw.githubusercontent.com/Azure/azure-skills/main/skills/azure-ai-openai-dotnet/SKILL.md" }
    @{ Name = "azure-ai-projects-dotnet"; Url = "https://raw.githubusercontent.com/Azure/azure-skills/main/skills/azure-ai-projects-dotnet/SKILL.md" }
    @{ Name = "azure-servicebus-dotnet"; Url = "https://raw.githubusercontent.com/Azure/azure-skills/main/skills/azure-servicebus-dotnet/SKILL.md" }
    @{ Name = "azure-resource-manager-postgresql-dotnet"; Url = "https://raw.githubusercontent.com/Azure/azure-skills/main/skills/azure-resource-manager-postgresql-dotnet/SKILL.md" }
    @{ Name = "azure-search-documents-dotnet"; Url = "https://raw.githubusercontent.com/Azure/azure-skills/main/skills/azure-search-documents-dotnet/SKILL.md" }
    @{ Name = "frontend-ui-dark-ts"; Url = "https://raw.githubusercontent.com/Azure/azure-skills/main/skills/frontend-ui-dark-ts/SKILL.md" }
    # OpenAI
    @{ Name = "aspnet-core"; Url = "https://raw.githubusercontent.com/openai/agent-skills/main/skills/aspnet-core/SKILL.md" }
    # Sentry
    @{ Name = "sentry-nextjs-sdk"; Url = "https://raw.githubusercontent.com/getsentry/sentry-agent-skills/main/skills/sentry-nextjs-sdk/SKILL.md" }
    # Trail of Bits
    @{ Name = "insecure-defaults"; Url = "https://raw.githubusercontent.com/trailofbits/skills/main/skills/insecure-defaults/SKILL.md" }
    @{ Name = "differential-review"; Url = "https://raw.githubusercontent.com/trailofbits/skills/main/skills/differential-review/SKILL.md" }
    # Supabase
    @{ Name = "supabase-postgres-best-practices"; Url = "https://raw.githubusercontent.com/supabase/agent-skills/main/skills/supabase-postgres-best-practices/SKILL.md" }
    # Cloudflare
    @{ Name = "cloudflare"; Url = "https://raw.githubusercontent.com/cloudflare/agent-skills/main/skills/cloudflare/SKILL.md" }
    # Auth0
    @{ Name = "auth0-aspnetcore-api"; Url = "https://raw.githubusercontent.com/auth0/agent-skills/main/plugins/auth0/skills/auth0-aspnetcore-api/SKILL.md" }
    @{ Name = "auth0-nextjs"; Url = "https://raw.githubusercontent.com/auth0/agent-skills/main/plugins/auth0/skills/auth0-nextjs/SKILL.md" }
    # Trail of Bits (static analysis sub-skills)
    @{ Name = "codeql"; Url = "https://raw.githubusercontent.com/trailofbits/skills/main/plugins/static-analysis/skills/codeql/SKILL.md" }
    @{ Name = "semgrep"; Url = "https://raw.githubusercontent.com/trailofbits/skills/main/plugins/static-analysis/skills/semgrep/SKILL.md" }
    @{ Name = "sarif-parsing"; Url = "https://raw.githubusercontent.com/trailofbits/skills/main/plugins/static-analysis/skills/sarif-parsing/SKILL.md" }
    # Vercel
    @{ Name = "next-cache-components-adoption"; Url = "https://raw.githubusercontent.com/vercel/next.js/canary/skills/next-cache-components-adoption/SKILL.md" }
    @{ Name = "next-cache-components-optimizer"; Url = "https://raw.githubusercontent.com/vercel/next.js/canary/skills/next-cache-components-optimizer/SKILL.md" }
    @{ Name = "next-dev-loop"; Url = "https://raw.githubusercontent.com/vercel/next.js/canary/skills/next-dev-loop/SKILL.md" }
    # HashiCorp
    @{ Name = "azure-verified-modules"; Url = "https://raw.githubusercontent.com/hashicorp/agent-skills/main/terraform/code-generation/skills/azure-verified-modules/SKILL.md" }
)

$ok = 0; $fail = 0
foreach ($skill in $skills) {
    $dir = Join-Path $base $skill.Name
    $file = Join-Path $dir "SKILL.md"
    if (!(Test-Path $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
    try {
        Invoke-WebRequest -Uri $skill.Url -OutFile $file -UseBasicParsing
        Write-Host "  OK: $($skill.Name)"
        $ok++
    } catch {
        Write-Host "  FAIL: $($skill.Name)"
        $fail++
    }
}

Write-Host "`nResult: $ok OK, $fail failed (total $($skills.Count))"

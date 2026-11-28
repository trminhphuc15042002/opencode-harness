# Fetch the volt skill packs into this directory (skills\volt, inside the repo; OpenCode reaches it through the skills junction).
# Usage: powershell -NoProfile -ExecutionPolicy Bypass -File <repo>\skills\volt\download-all.ps1 [-DryRun] [-OnlyMissing]
#
# The pack list is skills\volt.upstream.json. Only entries with status "pinned" are fetched, and only from
# https://raw.githubusercontent.com/<owner>/<repo>/<40-hex commit>/<path>/<file>, never from a branch name.
# Every download goes to a temp folder first and is checked against the manifest's contentHash; on a mismatch
# the temp folder is deleted and nothing in skills\volt changes (fail closed). Entries with status "unresolved"
# are reported and skipped. Safe to run again: a pack whose files already match the hash is left alone.
# -DryRun prints the plan and writes nothing (no network). -OnlyMissing skips packs that already have every file.
# Exit code 0 only when every pinned pack is present with the pinned hash; 1 on any failure.
param([switch]$DryRun, [switch]$OnlyMissing)
$ErrorActionPreference = 'Stop'
$base = $PSScriptRoot
$manifestPath = Join-Path (Split-Path $base -Parent) 'volt.upstream.json'
if ((Split-Path (Split-Path $base -Parent) -Leaf) -ne 'skills') { throw "Expected this script inside <repo>\skills\volt, found it in $base" }
if (-not (Test-Path $manifestPath)) { throw "Missing manifest $manifestPath; restore it from git (git checkout -- skills/volt.upstream.json)" }
try { $manifest = Get-Content -Raw -Encoding UTF8 $manifestPath | ConvertFrom-Json } catch { throw "Cannot parse ${manifestPath}: $_" }
if (-not $manifest.packs) { throw "$manifestPath has no packs" }

# Same hash as tests/test_volt_manifest.py: sha256 over '<relative path>\0<sha256 of the file with CRLF turned into LF>\n' per file, files sorted by path (ordinal).
function Get-NormalisedSha256([byte[]]$bytes) {
    $out = New-Object System.Collections.Generic.List[byte] ($bytes.Length)
    for ($i = 0; $i -lt $bytes.Length; $i++) {
        if ($bytes[$i] -eq 13 -and ($i + 1) -lt $bytes.Length -and $bytes[$i + 1] -eq 10) { continue }
        $out.Add($bytes[$i])
    }
    $sha = [System.Security.Cryptography.SHA256]::Create()
    try { return ([BitConverter]::ToString($sha.ComputeHash($out.ToArray())) -replace '-', '').ToLower() } finally { $sha.Dispose() }
}
function Get-PackHash([string]$dir) {
    $root = (Resolve-Path $dir).Path.TrimEnd('\')
    $rels = @(Get-ChildItem $root -Recurse -File | ForEach-Object { $_.FullName.Substring($root.Length + 1).Replace('\', '/') })
    [Array]::Sort($rels, [StringComparer]::Ordinal)
    $enc = New-Object System.Text.UTF8Encoding($false)
    $buf = New-Object System.IO.MemoryStream
    foreach ($rel in $rels) {
        $line = $enc.GetBytes($rel + [char]0 + (Get-NormalisedSha256 ([System.IO.File]::ReadAllBytes((Join-Path $root $rel.Replace('/', '\'))))) + "`n")
        $buf.Write($line, 0, $line.Length)
    }
    $sha = [System.Security.Cryptography.SHA256]::Create()
    try { return ([BitConverter]::ToString($sha.ComputeHash($buf.ToArray())) -replace '-', '').ToLower() } finally { $sha.Dispose() }
}

$ok = 0; $unchanged = 0; $skipped = 0; $fail = 0; $total = 0
$stage = Join-Path ([System.IO.Path]::GetTempPath()) ("volt-" + [guid]::NewGuid().ToString('N'))
try {
    foreach ($entry in $manifest.packs.PSObject.Properties) {
        $name = $entry.Name; $pack = $entry.Value; $total++
        if ($name -notmatch '^[a-z0-9][a-z0-9-]*$') { Write-Host "  FAIL: $name - invalid pack name"; $fail++; continue }
        if ($pack.status -ne 'pinned') { Write-Host "  SKIP: $name - $($pack.status): $($pack.reason)"; $skipped++; continue }
        if ($pack.revision -notmatch '^[0-9a-f]{40}$') { Write-Host "  FAIL: $name - revision is not a 40-hex commit"; $fail++; continue }
        if ($pack.repository -notmatch '^https://github\.com/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)$') { Write-Host "  FAIL: $name - repository is not a github.com URL"; $fail++; continue }
        $slug = $Matches[1]
        $dest = Join-Path $base $name
        if ($OnlyMissing -and (@($pack.files | Where-Object { -not (Test-Path (Join-Path $dest $_)) }).Count -eq 0)) { Write-Host "  EXISTS: $name"; $unchanged++; continue }
        if ((Test-Path $dest) -and (Get-PackHash $dest) -eq $pack.contentHash) { Write-Host "  OK (unchanged): $name"; $unchanged++; continue }
        if ($DryRun) { foreach ($f in $pack.files) { Write-Host "  DRYRUN: $name <- https://raw.githubusercontent.com/$slug/$($pack.revision)/$($pack.path)/$f" }; $skipped++; continue }
        $work = Join-Path $stage $name
        try {
            New-Item -ItemType Directory -Path $work -Force | Out-Null
            foreach ($f in $pack.files) {
                if ($f -notmatch '^[A-Za-z0-9_.-]+(/[A-Za-z0-9_.-]+)*$' -or $f -match '(^|/)\.\.(/|$)') { throw "unsafe file name $f" }
                $target = Join-Path $work $f.Replace('/', '\')
                New-Item -ItemType Directory -Path (Split-Path $target -Parent) -Force | Out-Null
                Invoke-WebRequest -Uri "https://raw.githubusercontent.com/$slug/$($pack.revision)/$($pack.path)/$f" -OutFile $target -UseBasicParsing
            }
            $got = Get-PackHash $work
            if ($got -ne $pack.contentHash) { throw "hash mismatch (got $got, pinned $($pack.contentHash))" }
            foreach ($f in $pack.files) {
                $target = Join-Path $dest $f.Replace('/', '\')
                New-Item -ItemType Directory -Path (Split-Path $target -Parent) -Force | Out-Null
                Copy-Item (Join-Path $work $f.Replace('/', '\')) $target -Force
            }
            Write-Host "  OK: $name"; $ok++
        } catch {
            Write-Host "  FAIL: $name - $_"; $fail++
        } finally {
            if (Test-Path $work) { Remove-Item $work -Recurse -Force }
        }
    }
} finally {
    if (Test-Path $stage) { Remove-Item $stage -Recurse -Force }
}

Write-Host "`nResult: $ok fetched, $unchanged already current, $skipped skipped, $fail failed (total $total)"
if ($fail -gt 0) { exit 1 }

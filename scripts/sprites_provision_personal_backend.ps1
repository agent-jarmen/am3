<#
.SYNOPSIS
Provision or update the Agentic Memory personal backend Sprite.

.DESCRIPTION
This script is the local orchestrator for the parallel-first Sprites pilot. It
requires an authenticated Sprites CLI. It creates the Sprite if needed, uploads
the repo-side Sprite scripts, runs bootstrap, and prints the next manual steps
for secrets and data import.
#>

[CmdletBinding()]
param(
    [string]$SpriteName = "agentic-memory-personal",
    [string]$SpriteExe = "$env:USERPROFILE\bin\sprite.exe",
    [string]$RepoUrl = "https://github.com/jarmen423/agent-memory-hosted.git",
    [string]$Branch = "main"
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path $SpriteExe)) {
    throw "Sprites CLI not found at $SpriteExe. Run scripts\sprites_install_cli.ps1 first."
}

function Invoke-Sprite {
    param([Parameter(ValueFromRemainingArguments = $true)][string[]]$Args)
    & $SpriteExe @Args
    if ($LASTEXITCODE -ne 0) {
        throw "sprite $($Args -join ' ') failed with exit code $LASTEXITCODE"
    }
}

$orgList = & $SpriteExe org list 2>&1
if ($LASTEXITCODE -ne 0 -or ($orgList -join "`n") -match "No authentication found|No organizations found") {
    throw "Sprites CLI is not authenticated. Run '$SpriteExe login' or '$SpriteExe auth setup --token <token>' first."
}

$listOutput = & $SpriteExe list 2>&1
if (($listOutput -join "`n") -notmatch [regex]::Escape($SpriteName)) {
    Invoke-Sprite create $SpriteName
}

Invoke-Sprite use $SpriteName

$bundleDir = Join-Path (Get-Location) ".migration\sprites-personal"
New-Item -ItemType Directory -Force -Path $bundleDir | Out-Null
$sourceBundle = Join-Path $bundleDir "agentic-memory-source.tgz"
$manifest = Join-Path $bundleDir "agentic-memory-source-files.txt"

if (Test-Path $sourceBundle) {
    Remove-Item -LiteralPath $sourceBundle -Force
}

$tracked = git ls-files
if ($LASTEXITCODE -ne 0) {
    throw "git ls-files failed while building source bundle manifest"
}

$extra = @()
$extra += Get-ChildItem deploy\sprites -Recurse -File | ForEach-Object { Resolve-Path -Relative $_.FullName }
$extra += Resolve-Path -Relative docs\hosting\SPRITES_PILOT_RUNBOOK.md
$extra += Get-ChildItem scripts -Filter "sprites_*.ps1" -File | ForEach-Object { Resolve-Path -Relative $_.FullName }

($tracked + $extra |
    ForEach-Object { $_.ToString() -replace '^[.][\\/]', '' -replace '\\', '/' } |
    Where-Object { $_ } |
    Sort-Object -Unique) | Set-Content -Path $manifest -Encoding utf8

tar.exe -czf $sourceBundle -T $manifest
if ($LASTEXITCODE -ne 0) {
    throw "Failed to create source bundle at $sourceBundle"
}

$uploads = @(
    ".migration/sprites-personal/agentic-memory-source.tgz:/tmp/agentic-memory-source.tgz",
    "deploy/sprites/bootstrap_personal_backend.sh:/tmp/bootstrap_personal_backend.sh",
    "deploy/sprites/start_personal_backend.sh:/tmp/start_personal_backend.sh",
    "deploy/sprites/validate_personal_backend.sh:/tmp/validate_personal_backend.sh"
)

$execArgs = @("exec", "--sprite", $SpriteName)
foreach ($upload in $uploads) {
    $execArgs += @("--file", $upload)
}
$execArgs += @("--", "bash", "-lc", "chmod +x /tmp/*personal_backend.sh && AGENTIC_MEMORY_REPO_URL='$RepoUrl' AGENTIC_MEMORY_BRANCH='$Branch' /tmp/bootstrap_personal_backend.sh")

Invoke-Sprite @execArgs

Write-Host ""
Write-Host "Sprite bootstrap ran for $SpriteName."
Write-Host "Next steps:"
Write-Host "1. Put real secrets in /etc/agentic-memory/am-server.env inside the Sprite."
Write-Host "2. Import Neo4j/product-state data using scripts\sprites_export_current_backend.ps1 and scripts\sprites_import_personal_backend.ps1."
Write-Host "3. Run from repo root: $SpriteExe exec --sprite $SpriteName --file `"deploy/sprites/start_personal_backend.sh:/tmp/start_personal_backend.sh`" -- bash -lc `"chmod +x /tmp/start_personal_backend.sh && /tmp/start_personal_backend.sh`""
Write-Host "4. Run from repo root: $SpriteExe exec --sprite $SpriteName --file `"deploy/sprites/validate_personal_backend.sh:/tmp/validate_personal_backend.sh`" -- bash -lc `"chmod +x /tmp/validate_personal_backend.sh && /tmp/validate_personal_backend.sh`""

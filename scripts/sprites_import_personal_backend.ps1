<#
.SYNOPSIS
Import a current-backend migration bundle into the personal backend Sprite.

.DESCRIPTION
Uploads the exported tarball to the Sprite, restores product-state, overlays the
env file for manual review, and restores the Neo4j dump into the bundled Neo4j
container when present.
#>

[CmdletBinding()]
param(
    [string]$BundlePath = "",
    [string]$RemoteBundlePath = "",
    [string]$SpriteName = "agentic-memory-personal",
    [string]$SpriteExe = "$env:USERPROFILE\bin\sprite.exe"
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path $SpriteExe)) {
    throw "Sprites CLI not found at $SpriteExe"
}

if (-not $RemoteBundlePath) {
    if (-not $BundlePath) {
        throw "Provide either -BundlePath for local upload or -RemoteBundlePath for an already uploaded bundle."
    }
    if (-not (Test-Path $BundlePath)) {
        throw "Bundle not found: $BundlePath"
    }

    $fullBundlePath = (Resolve-Path $BundlePath).Path
    $uploadDir = Join-Path (Get-Location) ".migration\sprites-personal"
    New-Item -ItemType Directory -Force -Path $uploadDir | Out-Null
    $uploadCopy = Join-Path $uploadDir "agentic-memory-sprites-export-upload.tgz"
    Copy-Item -LiteralPath $fullBundlePath -Destination $uploadCopy -Force

    & $SpriteExe exec --sprite $SpriteName `
        --file ".migration/sprites-personal/agentic-memory-sprites-export-upload.tgz:/tmp/agentic-memory-sprites-export.tgz" `
        -- bash -lc "test -f /tmp/agentic-memory-sprites-export.tgz"
    if ($LASTEXITCODE -ne 0) {
        throw "sprite bundle upload failed with exit code $LASTEXITCODE"
    }
    $RemoteBundlePath = "/tmp/agentic-memory-sprites-export.tgz"
}

$remoteImportScript = @'
set -euo pipefail
work=/tmp/agentic-memory-sprites-import
rm -rf "$work"
mkdir -p "$work"
tar -C "$work" -xzf "__REMOTE_BUNDLE_PATH__"

sudo mkdir -p /var/lib/agentic-memory /etc/agentic-memory

if [ -f "$work/product-state.json" ]; then
  sudo cp "$work/product-state.json" /var/lib/agentic-memory/product-state.json
  sudo chmod 600 /var/lib/agentic-memory/product-state.json
fi

if [ -f "$work/am-server.env" ]; then
  sudo cp "$work/am-server.env" /etc/agentic-memory/am-server.env.imported
  sudo chmod 600 /etc/agentic-memory/am-server.env.imported
  echo "Imported env to /etc/agentic-memory/am-server.env.imported for manual review."
  echo "Do not overwrite /etc/agentic-memory/am-server.env until Sprite URL and Neo4j settings are adjusted."
fi

if [ -f "$work/neo4j.dump" ]; then
  if ! command -v docker >/dev/null 2>&1; then
    echo "Docker not available; cannot restore bundled Neo4j dump automatically." >&2
    exit 20
  fi
  if ! docker info >/dev/null 2>&1; then
    sudo mkdir -p /var/run /var/log/agentic-memory
    nohup sudo dockerd --host=unix:///var/run/docker.sock >/var/log/agentic-memory/dockerd.log 2>&1 &
    for _ in $(seq 1 30); do
      docker info >/dev/null 2>&1 && break
      sleep 1
    done
  fi
  docker info >/dev/null 2>&1
  cd /srv/agentic-memory
  docker compose -f docker-compose.prod.yml --env-file /etc/agentic-memory/am-server.env stop am-server || true
  docker compose -f docker-compose.prod.yml --env-file /etc/agentic-memory/am-server.env stop neo4j || true
  if [ -f "$work/product-state.json" ]; then
    docker volume create agentic-memory_agentic_memory_state >/dev/null
    docker run --rm \
      -v agentic-memory_agentic_memory_state:/state \
      -v "$work:/import:ro" \
      busybox sh -c 'mkdir -p /state && cp /import/product-state.json /state/product-state.json && chmod 600 /state/product-state.json'
  fi
  docker compose -f docker-compose.prod.yml --env-file /etc/agentic-memory/am-server.env --profile bundled-neo4j run --rm --no-deps \
    -v "$work:/import:ro" \
    neo4j neo4j-admin database load neo4j --from-path=/import --overwrite-destination=true
  docker compose -f docker-compose.prod.yml --env-file /etc/agentic-memory/am-server.env --profile bundled-neo4j up -d neo4j
fi
'@
$remoteImportScript = $remoteImportScript.Replace("__REMOTE_BUNDLE_PATH__", $RemoteBundlePath.Replace("'", "'\''"))

& $SpriteExe exec --sprite $SpriteName `
    -- bash -lc $remoteImportScript
if ($LASTEXITCODE -ne 0) {
    throw "sprite import exec failed with exit code $LASTEXITCODE"
}

Write-Host "Import completed for $SpriteName. Review /etc/agentic-memory/am-server.env.imported inside the Sprite before replacing the active env file."

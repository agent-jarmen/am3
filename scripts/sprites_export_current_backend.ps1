<#
.SYNOPSIS
Export the current GCP-hosted personal backend data for Sprites migration.

.DESCRIPTION
Creates a timestamped migration bundle on the current backend host, then copies
it to a local ignored directory. The remote command is conservative: it reads
health endpoints, copies the am-server env file and product state when present,
and tries both Docker and native Neo4j dump paths.
#>

[CmdletBinding()]
param(
    [string]$SshHost = "m26-vm",
    [string]$RemoteRepo = "/srv/agentic-memory",
    [string]$RemoteEnv = "/etc/agentic-memory/am-server.env",
    [string]$RemoteProductState = "",
    [string]$LocalOutDir = ".migration\sprites-personal",
    [switch]$StopServicesForDump
)

$ErrorActionPreference = "Stop"

New-Item -ItemType Directory -Force -Path $LocalOutDir | Out-Null

$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$remoteBundle = "/tmp/agentic-memory-sprites-export-$stamp.tgz"
$stopServicesForDumpValue = if ($StopServicesForDump) { "1" } else { "0" }

$remoteScript = @"
set -euo pipefail
work="/tmp/agentic-memory-sprites-export-$stamp"
rm -rf "`$work"
mkdir -p "`$work"

date -Is > "`$work/exported_at.txt"
hostname > "`$work/source_host.txt"

if [ -d "$RemoteRepo/.git" ]; then
  git -C "$RemoteRepo" rev-parse HEAD > "`$work/git_sha.txt" || true
fi

curl -fsS http://127.0.0.1:8765/health > "`$work/health.json" || true
curl -fsS http://127.0.0.1:8765/health/onboarding > "`$work/health_onboarding.json" || true

if [ -f "$RemoteEnv" ]; then
  sudo cp "$RemoteEnv" "`$work/am-server.env"
  sudo chown "`$(id -u):`$(id -g)" "`$work/am-server.env"
fi

for product_state in \
  "$RemoteProductState" \
  "/var/lib/agentic-memory/product-state.json" \
  "/home/josh/.agentic-memory/product-state.json" \
  "/root/.agentic-memory/product-state.json"; do
  if [ -n "`$product_state" ] && [ -f "`$product_state" ]; then
    sudo cp "`$product_state" "`$work/product-state.json"
    sudo chown "`$(id -u):`$(id -g)" "`$work/product-state.json"
    echo "`$product_state" > "`$work/product-state.source.txt"
    break
  fi
done

neo4j_container=""
if [ -f "$RemoteEnv" ]; then
  neo4j_uri="`$(sudo grep -E '^NEO4J_URI=' "$RemoteEnv" | tail -n 1 | cut -d= -f2- | tr -d '\"' || true)"
  case "`$neo4j_uri" in
    *:7667*) neo4j_container="agentic-memory-neo4j" ;;
    *:7687*) neo4j_container="agent-memory-labs-public" ;;
  esac
fi

if [ -z "`$neo4j_container" ] && command -v docker >/dev/null 2>&1; then
  if docker ps --format '{{.Names}} {{.Ports}}' | grep -q '^agentic-memory-neo4j .*7667->7687'; then
    neo4j_container="agentic-memory-neo4j"
  elif docker ps --format '{{.Names}} {{.Ports}}' | grep -q '^agent-memory-labs-public .*7687->7687'; then
    neo4j_container="agent-memory-labs-public"
  elif docker ps --format '{{.Names}}' | grep -q '^agentic-memory-neo4j-prod$'; then
    neo4j_container="agentic-memory-neo4j-prod"
  fi
fi

if [ -n "`$neo4j_container" ] && command -v docker >/dev/null 2>&1 && docker ps --format '{{.Names}}' | grep -q "^`$neo4j_container`$"; then
  echo "`$neo4j_container" > "`$work/neo4j.container.txt"
  docker exec "`$neo4j_container" rm -f /tmp/neo4j.dump
  if ! docker exec "`$neo4j_container" neo4j-admin database dump neo4j --to-path=/tmp --overwrite-destination=true; then
    if [ "$stopServicesForDumpValue" != "1" ]; then
      echo "Neo4j dump failed while database was online. Re-run with -StopServicesForDump to allow a short am-server/Neo4j database pause." >&2
      exit 30
    fi

    restart_paused_services() {
      docker start "`$neo4j_container" >/dev/null 2>&1 || true
      sudo systemctl start am-server >/dev/null 2>&1 || true
    }
    trap restart_paused_services EXIT

    neo4j_image="`$(docker inspect --format '{{.Config.Image}}' "`$neo4j_container")"
    sudo systemctl stop am-server || true
    docker stop "`$neo4j_container"
    chmod 0777 "`$work"
    docker run --rm --volumes-from "`$neo4j_container" -v "`$work:/backup" "`$neo4j_image" \
      neo4j-admin database dump neo4j --to-path=/backup --overwrite-destination=true
    restart_paused_services
    trap - EXIT
  fi
  if [ ! -f "`$work/neo4j.dump" ]; then
    docker cp "`$neo4j_container:/tmp/neo4j.dump" "`$work/neo4j.dump"
  fi
elif command -v neo4j-admin >/dev/null 2>&1; then
  sudo neo4j-admin database dump neo4j --to-path="`$work" --overwrite-destination=true || true
  sudo chown "`$(id -u):`$(id -g)" "`$work"/neo4j.dump 2>/dev/null || true
fi

tar -C "`$work" -czf "$remoteBundle" .
echo "$remoteBundle"
"@

ssh $SshHost $remoteScript
scp "${SshHost}:$remoteBundle" $LocalOutDir

Write-Host "Export copied to $LocalOutDir"
Write-Host "Bundle: $(Join-Path $LocalOutDir (Split-Path $remoteBundle -Leaf))"

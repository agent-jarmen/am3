#!/usr/bin/env bash
# Prepare a fresh Sprite to run the personal Agentic Memory backend.
#
# This script intentionally avoids embedding secrets. Copy
# am-server.env.sprite.example to /etc/agentic-memory/am-server.env and edit it
# after bootstrap completes.

set -euo pipefail

REPO_URL="${AGENTIC_MEMORY_REPO_URL:-https://github.com/jarmen423/agent-memory-hosted.git}"
REPO_DIR="${AGENTIC_MEMORY_REPO_DIR:-/srv/agentic-memory}"
BRANCH="${AGENTIC_MEMORY_BRANCH:-main}"
RUN_USER="${USER:-$(id -un)}"

echo "[sprites-bootstrap] Installing base packages"
sudo apt-get update
sudo apt-get install -y \
  ca-certificates \
  curl \
  git \
  gnupg \
  jq \
  lsb-release \
  nodejs \
  npm \
  python3 \
  python3-venv \
  rsync \
  unzip

if ! command -v docker >/dev/null 2>&1; then
  echo "[sprites-bootstrap] Docker is missing; installing Docker Engine"
  sudo install -m 0755 -d /etc/apt/keyrings
  curl -fsSL https://download.docker.com/linux/ubuntu/gpg |
    sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg
  sudo chmod a+r /etc/apt/keyrings/docker.gpg
  . /etc/os-release
  echo \
    "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu ${VERSION_CODENAME} stable" |
    sudo tee /etc/apt/sources.list.d/docker.list >/dev/null
  sudo apt-get update
  sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
fi

ensure_docker_daemon() {
  if docker info >/dev/null 2>&1; then
    return 0
  fi

  echo "[sprites-bootstrap] Starting Docker daemon"
  sudo mkdir -p /var/log/agentic-memory
  sudo nohup dockerd --host=unix:///var/run/docker.sock \
    >/var/log/agentic-memory/dockerd.log 2>&1 &

  for _ in $(seq 1 30); do
    if docker info >/dev/null 2>&1; then
      return 0
    fi
    sleep 1
  done

  return 1
}

if ! ensure_docker_daemon; then
  echo "[sprites-bootstrap] Docker is installed but not usable in this Sprite." >&2
  echo "[sprites-bootstrap] Last Docker daemon log lines:" >&2
  sudo tail -80 /var/log/agentic-memory/dockerd.log >&2 || true
  echo "[sprites-bootstrap] Stop here and use a native-service runtime or another provider." >&2
  exit 20
fi

if ! command -v spacetime >/dev/null 2>&1; then
  echo "[sprites-bootstrap] Installing SpacetimeDB CLI"
  curl -sSf https://install.spacetimedb.com | sh -s -- --yes
  export PATH="$HOME/.local/bin:$PATH"
fi

echo "[sprites-bootstrap] Preparing directories"
sudo mkdir -p /srv /etc/agentic-memory /var/lib/agentic-memory /var/log/agentic-memory
sudo chown -R "$RUN_USER":"$RUN_USER" /srv /var/lib/agentic-memory /var/log/agentic-memory

if [ -f /tmp/agentic-memory-source.tgz ]; then
  echo "[sprites-bootstrap] Installing uploaded source bundle to $REPO_DIR"
  rm -rf "$REPO_DIR"
  mkdir -p "$REPO_DIR"
  tar -C "$REPO_DIR" -xzf /tmp/agentic-memory-source.tgz
elif [ ! -d "$REPO_DIR/.git" ]; then
  echo "[sprites-bootstrap] Cloning $REPO_URL to $REPO_DIR"
  git clone --branch "$BRANCH" "$REPO_URL" "$REPO_DIR"
else
  echo "[sprites-bootstrap] Updating existing checkout"
  git -C "$REPO_DIR" fetch origin "$BRANCH"
  git -C "$REPO_DIR" switch "$BRANCH"
  git -C "$REPO_DIR" pull --ff-only origin "$BRANCH"
fi

if [ ! -f /etc/agentic-memory/am-server.env ]; then
  echo "[sprites-bootstrap] Installing env template"
  sudo cp "$REPO_DIR/deploy/sprites/am-server.env.sprite.example" /etc/agentic-memory/am-server.env
  sudo chmod 600 /etc/agentic-memory/am-server.env
fi

echo "[sprites-bootstrap] Bootstrap complete"
echo "[sprites-bootstrap] Edit /etc/agentic-memory/am-server.env and publish the temporal module before starting services."

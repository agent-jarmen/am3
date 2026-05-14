# Sprites Personal Runtime Pilot Runbook

This runbook moves the operator's personal Agentic Memory runtime to Sprites
without cutting over the public hosted backend. It lives under `docs/hosting`
because Sprites is not OpenClaw-specific. The same runtime serves OpenClaw,
hosted MCP, dashboard, temporal retrieval, future clients, and any other
Agentic Memory surface that talks to `am-server`.

SpacetimeDB is a first-class part of this application. The Sprite pilot is not
ready until Neo4j, SpacetimeDB, the temporal module, and `am-server` are all
healthy.

The pilot endpoint for this phase is the built-in Sprite HTTPS URL:

- `https://agentic-memory-personal-binjk.sprites.app`

Custom domains are not required for this pilot. ChatGPT, Claude, Codex,
OpenClaw, OAuth discovery, and MCP clients only need a stable public HTTPS URL.
Use the Sprite URL directly until the pilot has passed data migration,
wake/recovery, and client validation. A branded domain such as
`personal-backend.agentmemorylabs.com` can be revisited before broader external
user onboarding.

The current public endpoint remains:

- `https://backend.agentmemorylabs.com`

## 1. Local Prerequisites

Install the Sprites CLI:

```powershell
cd D:\code\agentic-memory
.\scripts\sprites_install_cli.ps1
```

Authenticate the CLI:

```powershell
C:\Users\jfrie\bin\sprite.exe login
```

Or use a token from Sprites:

```powershell
C:\Users\jfrie\bin\sprite.exe auth setup --token "<org/token-id/token-value>"
```

Confirm auth:

```powershell
C:\Users\jfrie\bin\sprite.exe org list
C:\Users\jfrie\bin\sprite.exe list
```

## 2. Create The Personal Sprite

```powershell
cd D:\code\agentic-memory
.\scripts\sprites_provision_personal_backend.ps1
```

This creates or reuses:

- `agentic-memory-personal`

It uploads and runs:

- `D:\code\agentic-memory\deploy\sprites\bootstrap_personal_backend.sh`

The bootstrap script installs base packages, verifies Docker, uploads the local
source bundle to `/srv/agentic-memory`, and installs an env template at:

- `/etc/agentic-memory/am-server.env`

## 3. Avoid The Broken Interactive Console

On this Windows/PowerShell setup, `sprite console` can open a remote prompt and
then fail to pass keyboard input. If you see:

```powershell
sprite@agentic-memory-personal:~$
```

but cannot type, detach with:

```text
Ctrl+\
```

If that does not work, close the terminal tab/window and clean up the stuck
shell sessions:

```powershell
sprite sessions list --sprite agentic-memory-personal
sprite sessions kill --sprite agentic-memory-personal <session-id>
```

Prefer non-interactive `sprite exec` commands for the pilot:

```powershell
sprite exec --sprite agentic-memory-personal --http-post -- bash -lc "sed -n '1,120p' /etc/agentic-memory/am-server.env"
```

## 4. Configure Secrets In The Sprite

Do not rely on `sprite console`. Edit a local copy and upload it, or use a
single non-interactive command. The target file is:

- `/etc/agentic-memory/am-server.env`

Required values:

- `NEO4J_PASSWORD`
- `AM_SERVER_API_KEYS`
- `AM_SERVER_INTERNAL_MCP_API_KEYS` when personal Codex should use `/mcp-full`
- at least one provider key, usually `GOOGLE_API_KEY`
- `AGENTIC_MEMORY_HOSTED_BASE_URL=https://agentic-memory-personal-binjk.sprites.app`
- `AM_PUBLIC_BASE_URL=https://agentic-memory-personal-binjk.sprites.app`
- `STDB_URI=http://host.docker.internal:3001` when `am-server` runs in Docker
- `STDB_MODULE_NAME=agentic-memory-temporal`
- `STDB_BINDINGS_MODULE=/app/packages/am-temporal-kg/generated-bindings/index.ts`

Do not leave `STDB_URI` blank. Temporal retrieval is a product contract, not a
pilot option.

For personal Codex access to the full internal MCP surface, the same token value
must be configured on both sides:

```text
Sprite server env:
  AM_SERVER_INTERNAL_MCP_API_KEYS=<token>

Windows user env:
  AGENT_MEMORY_MCP_BEARER_TOKEN=<same token>

Codex config:
  url = "https://agentic-memory-personal-binjk.sprites.app/mcp-full/"
  bearer_token_env_var = "AGENT_MEMORY_MCP_BEARER_TOKEN"
```

`bearer_token_env_var` is the variable name Codex reads locally. It is not the
token value and it is not the backend env var name.
Keep the trailing slash on `/mcp-full/`; the Sprite proxy currently fails MCP
streamable HTTP initialize requests sent to `/mcp-full` without the slash.

## 5. Start And Publish SpacetimeDB

Inside the Sprite, SpacetimeDB should listen on loopback port `3001`:

```powershell
sprite exec --sprite agentic-memory-personal --http-post -- bash -lc "command -v spacetime || curl -sSf https://install.spacetimedb.com | sh -s -- --yes"
sprite exec --sprite agentic-memory-personal --http-post -- bash -lc "nohup spacetime start --listen-addr 127.0.0.1:3001 >/var/log/agentic-memory/spacetimedb.log 2>&1 &"
```

Then publish the temporal module and generate bindings:

```powershell
sprite exec --sprite agentic-memory-personal --http-post -- bash -lc "cd /srv/agentic-memory && npm install"
sprite exec --sprite agentic-memory-personal --http-post -- bash -lc "cd /srv/agentic-memory && STDB_URI=http://127.0.0.1:3001 npm run publish:local --workspace am-temporal-kg"
sprite exec --sprite agentic-memory-personal --http-post -- bash -lc "cd /srv/agentic-memory && STDB_URI=http://127.0.0.1:3001 npm run generate:bindings --workspace am-temporal-kg"
```

## 6. Export Current Backend Data

From Windows:

```powershell
cd D:\code\agentic-memory
.\scripts\sprites_export_current_backend.ps1
```

The export lands under:

- `D:\code\agentic-memory\.migration\sprites-personal`

The bundle can contain:

- current git SHA
- current health JSON
- `am-server.env`
- `product-state.json`
- `neo4j.dump`, when the remote host can create one

Treat the bundle as sensitive because it may contain backend secrets.

## 7. Import Data Into The Sprite

Use the newest bundle:

```powershell
cd D:\code\agentic-memory
$bundle = Get-ChildItem .\.migration\sprites-personal\*.tgz | Sort-Object LastWriteTime -Descending | Select-Object -First 1
.\scripts\sprites_import_personal_backend.ps1 -BundlePath $bundle.FullName
```

Inside the Sprite, review:

```bash
sudo diff -u /etc/agentic-memory/am-server.env /etc/agentic-memory/am-server.env.imported || true
```

Do not blindly replace the active env file. The imported file likely still
references `backend.agentmemorylabs.com` and the old GCP-local Neo4j port.

## 8. Start The Sprite Backend

```powershell
C:\Users\jfrie\bin\sprite.exe exec --sprite agentic-memory-personal `
  --file "deploy/sprites/start_personal_backend.sh:/tmp/start_personal_backend.sh" `
  -- bash -lc "chmod +x /tmp/start_personal_backend.sh && /tmp/start_personal_backend.sh"
```

Validate inside the Sprite:

```powershell
C:\Users\jfrie\bin\sprite.exe exec --sprite agentic-memory-personal `
  --file "deploy/sprites/validate_personal_backend.sh:/tmp/validate_personal_backend.sh" `
  -- bash -lc "chmod +x /tmp/validate_personal_backend.sh && /tmp/validate_personal_backend.sh"
```

## 9. Create A Sprite Service For Port 8765

Create a Sprite service that starts our backend stack and declares port `8765`.
This is what makes the built-in Sprite URL route external HTTPS traffic to
`am-server`.

Inside the Sprite:

```shell
sprite-env services create agentic-memory-backend \
  --cmd bash \
  --args /srv/agentic-memory/deploy/sprites/start_personal_backend.sh \
  --dir /srv/agentic-memory \
  --http-port 8765
```
```shell
sprite-env services start agentic-memory-backend
sprite-env services list
```

## 10. Use The Built-In Sprite URL

Use the built-in Sprite URL for this pilot:

- `https://agentic-memory-personal-binjk.sprites.app`

Do not block the pilot on custom domains. The current CNAME experiment for
`personal-backend.agentmemorylabs.com` did not complete TLS successfully, and
the Sprite docs we checked did not expose a documented custom-domain setup flow.
That is fine for this phase because the Sprite URL is already public HTTPS.

Do not repoint `backend.agentmemorylabs.com` during this pilot.

## 11. Validate Client Surfaces

OpenClaw is only the first client to validate. This Sprite runtime is the
backend for every Agentic Memory surface that uses this personal endpoint.

Validate OpenClaw:

```powershell
openclaw agentic-memory doctor --hosted --backend-url https://agentic-memory-personal-binjk.sprites.app
openclaw agentic-memory setup --hosted --backend-url https://agentic-memory-personal-binjk.sprites.app
openclaw agentic-memory project status
```

Then run a real session and verify:

- session registration
- memory search
- turn ingest
- context resolve
- dashboard read APIs

Validate backend/public-style surfaces where applicable:

```powershell
.\scripts\sprites_validate_personal_backend.ps1 `
  -BackendUrl https://agentic-memory-personal-binjk.sprites.app `
  -ApiKey "<personal-api-key>"
```

Then run at least one known-good research/conversation search that requires the
temporal bridge. A successful dense-only response is not enough for readiness.

## 12. Wake And Recovery Check

Hibernate or let the Sprite sleep, then call:

```powershell
.\scripts\sprites_validate_personal_backend.ps1 `
  -BackendUrl https://agentic-memory-personal-binjk.sprites.app `
  -ApiKey "<personal-api-key>"
```

Record:

- cold wake latency
- first `/health` latency
- first search latency
- whether Neo4j recovered cleanly
- whether SpacetimeDB recovered cleanly

## 13. Rollback

Rollback starts with client reconfiguration because the public backend remains
on GCP during the pilot:

```powershell
openclaw agentic-memory setup --hosted --backend-url https://backend.agentmemorylabs.com
```

Only consider cutting over `backend.agentmemorylabs.com` after the personal
Sprite has passed data parity, wake/recovery, backup/restore, and cost checks.

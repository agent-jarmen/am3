# Sprite Backend Client Configuration

For the personal Sprite pilot, use the built-in Sprite HTTPS URL directly:

- `https://agentic-memory-personal-binjk.sprites.app`

Custom domains are not required for this pilot. The MCP clients and OAuth
metadata only need a stable public HTTPS origin. A branded domain can be added
later if we decide it is required for production polish or broader external
onboarding.

## Codex

```toml
[mcp_servers.agent-memory]
url = "https://agentic-memory-personal-binjk.sprites.app/mcp-full/"
enabled = true
startup_timeout_sec = 60
bearer_token_env_var = "AGENT_MEMORY_MCP_BEARER_TOKEN"
```

Keep the trailing slash on `/mcp-full/`. The Sprite proxy currently returns a
`502 Bad Gateway` for streamable HTTP `POST initialize` calls to `/mcp-full`
without the slash, while `/mcp-full/` handshakes correctly.

Set the bearer token in the user environment, not directly in
`config.toml`:

```powershell
[Environment]::SetEnvironmentVariable(
  "AGENT_MEMORY_MCP_BEARER_TOKEN",
  "YOUR_INTERNAL_MCP_KEY",
  "User"
)
```

`AGENT_MEMORY_MCP_BEARER_TOKEN` is the local Codex-side name for the same
secret value that the Sprite backend knows as `AM_SERVER_INTERNAL_MCP_API_KEYS`.
The names differ because Codex reads a local environment variable while
`am-server` validates incoming bearer tokens against its server-side env file.

Use this only if we set `AM_SERVER_INTERNAL_MCP_API_KEYS` on the Sprite:

```toml
[mcp_servers.agent-memory]
url = "https://agentic-memory-personal-binjk.sprites.app/mcp-full/"
enabled = true
startup_timeout_sec = 60
bearer_token_env_var = "AGENT_MEMORY_MCP_BEARER_TOKEN"
```

## AM SERVER API KEYS

- `AM_SERVER_PUBLIC_MCP_API_KEYS`: Codex, Claude, and OpenAI MCP clients for
  limited public-style endpoints such as `/mcp-codex/`, `/mcp-claude/`,
  `/mcp-openai/`, and `/mcp/`.
- `AM_SERVER_API_KEYS`: OpenClaw and REST API clients.
- `AM_SERVER_INTERNAL_MCP_API_KEYS`: internal `/mcp-full/`, if enabled.

OAuth clients do not use these bearer keys for normal OAuth authorization.
Bearer keys are still useful for direct MCP/client testing and non-OAuth
operator access.

For Codex `/mcp-full`, the value must line up exactly:

```text
Sprite /etc/agentic-memory/am-server.env:
  AM_SERVER_INTERNAL_MCP_API_KEYS=<token>

Windows user environment:
  AGENT_MEMORY_MCP_BEARER_TOKEN=<same token>

Codex config.toml:
  bearer_token_env_var = "AGENT_MEMORY_MCP_BEARER_TOKEN"
```

Do not put the literal token in `bearer_token_env_var`. That field is the name
of the environment variable Codex should read.

## .env file -> /etc/agentic-memory/am-server.env

On the Sprite, the active backend env file is:

- `/etc/agentic-memory/am-server.env`

For the pilot, these public base URLs should use the Sprite origin:

```bash
AGENTIC_MEMORY_HOSTED_BASE_URL=https://agentic-memory-personal-binjk.sprites.app
AM_PUBLIC_BASE_URL=https://agentic-memory-personal-binjk.sprites.app
```

Do not set these to `personal-backend.agentmemorylabs.com` unless custom-domain
TLS has been proven working for the Sprite endpoint.

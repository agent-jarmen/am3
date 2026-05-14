# Anthropic Support Matrix

Current as of April 27, 2026.

This matrix is the submission-facing truth table for the Anthropic remote MCP
path. It separates the hosted Agentic Memory MCP connector from the separate
OpenClaw plugin beta so reviewers do not receive a mixed product claim.

## Hosted Claude Connector

| Surface | Submission claim | Current evidence state | Reviewer-safe wording |
|---|---|---|---|
| Claude.ai | Supported after archived evidence review | Existing screenshots are archived under `G:\My Drive\kubuntu\agentic-memory\claude-mcp-evidence\evidence`; final submitter should pick the cleanest Claude.ai evidence image(s) for the form. | Agentic Memory is intended for Claude.ai remote MCP use through `https://mcp.agentmemorylabs.com/mcp-claude`; the submission should reference the archived OAuth/connector evidence. |
| Claude Desktop | Supported after archived evidence review | Existing screenshots are archived under `G:\My Drive\kubuntu\agentic-memory\claude-mcp-evidence\evidence`; final submitter should pick the cleanest Desktop evidence image(s) for the form. | Agentic Memory is intended for Claude Desktop custom connector use through the same hosted remote MCP endpoint; the submission should reference the archived connector-enabled evidence. |
| Claude Code | Supported after deployment parity check | `claude-code-auth-success.png` and retrieval/tool-trace screenshots are archived under `G:\My Drive\kubuntu\agentic-memory\claude-mcp-evidence\evidence`; confirm the hosted deployment includes the latest redirect/retrieval fixes before claiming it. | Claude Code support may be claimed if the final hosted smoke test still matches the archived direct CLI OAuth and retrieval evidence. |

## Public Endpoint And Auth

- Canonical endpoint: `https://mcp.agentmemorylabs.com/mcp-claude`
- Transport: streamable HTTP
- Primary submission auth: OAuth 2.0 authorization code flow with PKCE
- Reviewer fallback during rollout: bearer key via `AM_SERVER_PUBLIC_MCP_API_KEYS`
- Public tool count: `10`
- Public write tools:
  - `memory_ingest_research`
  - `add_message`
- Public internet side effects: none; writes are limited to private Agentic Memory backend state.

## Frozen Public Tool Contract

Read tools:

- `search_codebase`
- `get_file_dependencies`
- `trace_execution_path`
- `search_all_memory`
- `list_project_and_repo_ids`
- `search_web_memory`
- `search_conversations`
- `get_conversation_context`

Write tools:

- `memory_ingest_research`
- `add_message`

## OpenClaw Boundary

OpenClaw is not the Anthropic remote MCP connector.

- OpenClaw package: `agentic-memory-openclaw`
- OpenClaw runtime plugin id: `agentic-memory`
- Current OpenClaw status: private beta/operator package, not a submitted Anthropic directory connector
- OpenClaw docs and listing assets:
  - `D:\code\agentic-memory\docs\openclaw\README.md`
  - `D:\code\agentic-memory\docs\openclaw\guides\PRIVATE_BETA_QUICKSTART.md`
  - `D:\code\agentic-memory\docs\openclaw\marketplace\OPENCLAW_PLUGIN_LISTING.md`

## Current Truthfulness Rules

- Claim Claude.ai, Claude Desktop, and Claude Code only for surfaces whose
  archived screenshots are selected and whose final hosted smoke checks still
  pass.
- Do not claim Claude Code support from IP allowlisting, OAuth code presence, or
  callback-route implementation alone.
- Do not describe OpenClaw as an Anthropic listing or Claude connector.
- Keep the tool count at `10` unless `src/am_server/mcp_profiles.py` changes.

# Anthropic Evidence Checklist

Current as of April 27, 2026.

Use this checklist immediately before submitting the Anthropic remote MCP
connector. It records exact URLs and commands so the evidence packet can be
reproduced instead of relying on memory of a prior dry run.

## Public URL Checks

Run from a network that is not the production VM and is not relying on a private
VPN route.

```powershell
Invoke-WebRequest -UseBasicParsing -Uri https://mcp.agentmemorylabs.com/health
Invoke-WebRequest -UseBasicParsing -Uri https://mcp.agentmemorylabs.com/publication/agentic-memory
Invoke-WebRequest -UseBasicParsing -Uri https://mcp.agentmemorylabs.com/publication/docs
Invoke-WebRequest -UseBasicParsing -Uri https://mcp.agentmemorylabs.com/publication/docs/claude
Invoke-WebRequest -UseBasicParsing -Uri https://mcp.agentmemorylabs.com/publication/privacy
Invoke-WebRequest -UseBasicParsing -Uri https://mcp.agentmemorylabs.com/publication/terms
Invoke-WebRequest -UseBasicParsing -Uri https://mcp.agentmemorylabs.com/publication/support
Invoke-WebRequest -UseBasicParsing -Uri https://mcp.agentmemorylabs.com/publication/dpa
```

Expected result:

- each request returns `200`
- the overview page names the Claude endpoint as
  `https://mcp.agentmemorylabs.com/mcp-claude`
- the overview page says Claude Code support should only be claimed after direct
  validation

## OAuth Metadata Checks

```powershell
Invoke-WebRequest -UseBasicParsing -Uri https://mcp.agentmemorylabs.com/.well-known/oauth-authorization-server
Invoke-WebRequest -UseBasicParsing -Uri https://mcp.agentmemorylabs.com/.well-known/oauth-protected-resource
```

Expected result:

- authorization-server metadata returns `200`
- protected-resource metadata returns `200`
- authorization endpoint is `https://mcp.agentmemorylabs.com/oauth/authorize`
- token endpoint is `https://mcp.agentmemorylabs.com/oauth/token`
- registration endpoint is `https://mcp.agentmemorylabs.com/oauth/register`
- supported scope includes `mcp:tools`

## MCP Auth-Gate Check

Use `GET`, not `HEAD`, for the public auth-gate smoke check. The hosted surface
currently returns the expected OAuth challenge on `GET /mcp-claude/`.

```powershell
try {
  Invoke-WebRequest -UseBasicParsing -Uri https://mcp.agentmemorylabs.com/mcp-claude/ -MaximumRedirection 0
} catch {
  $_.Exception.Response.StatusCode.value__
  $_.Exception.Response.Headers["WWW-Authenticate"]
  $_.Exception.Response.Headers["x-agentic-memory-mcp-surface"]
  $_.Exception.Response.Headers["x-agentic-memory-mcp-auth-surface"]
}
```

Expected result:

- status is `401`
- `WWW-Authenticate` points at
  `https://mcp.agentmemorylabs.com/.well-known/oauth-protected-resource`
- `x-agentic-memory-mcp-surface` is `claude`
- `x-agentic-memory-mcp-auth-surface` is `mcp_public`

Known client-method note:

- `Invoke-WebRequest -Method Head` returned `500` during the April 27, 2026 live
  check, while `curl.exe -I` returned the expected `401` challenge headers. Use
  `GET` as the canonical submission evidence until HEAD behavior is verified
  consistently across clients.

## Tool Contract Check

The authenticated operator check requires a backend/operator token. Do not paste
the token into screenshots or repo files.

```powershell
$headers = @{ Authorization = "Bearer <operator-or-reviewer-token>" }
Invoke-WebRequest -UseBasicParsing -Headers $headers -Uri https://mcp.agentmemorylabs.com/health/mcp-surfaces
```

Expected result:

- the `claude` surface reports `mount_path` `/mcp-claude`
- the public tool list contains exactly the 10 tools in
  `docs/publication/anthropic/SUPPORT_MATRIX.md`
- no internal/admin tools appear on public mounts
- `annotation_coverage_complete` is `true` for the public surface

## Claude.ai Evidence To Archive

- Existing local archive path:
  `G:\My Drive\kubuntu\agentic-memory\claude-mcp-evidence\evidence`
- Screenshot or transcript of adding the custom connector to Claude.ai.
- Screenshot or transcript of the OAuth authorization flow completing with the
  reviewer account.
- Screenshot or transcript of the visible tool list or a successful tool call.
- At least one successful example from `USAGE_EXAMPLES.md`.
- Evidence path or archive reference added to
  `docs/publication/status/EVIDENCE.md`.

## Claude Desktop Evidence To Archive

- Existing local archive path:
  `G:\My Drive\kubuntu\agentic-memory\claude-mcp-evidence\evidence`
- Screenshot or transcript of configuring the custom connector in Claude
  Desktop.
- Screenshot or transcript of OAuth authorization completing with the reviewer
  account.
- Screenshot or transcript of the connector enabled and available in a chat.
- At least one successful example from `USAGE_EXAMPLES.md`.
- Evidence path or archive reference added to
  `docs/publication/status/EVIDENCE.md`.

## Claude Code Evidence To Archive Before Claiming Support

Do not include Claude Code in the public support claim until all rows below are
complete and the latest hosted deployment has been smoke-tested.

- Direct Claude Code connection to `https://mcp.agentmemorylabs.com/mcp-claude`
  succeeds from a user machine. Existing archive candidate:
  `claude-code-auth-success.png`.
- OAuth loopback redirect succeeds under the production auth settings.
- Tool listing matches the same 10-tool public contract.
- One read example and one explicit write example pass. Existing read/retrieval
  archive candidates: `retrieval-plus-tool-trace.png` and
  `retrieval-plus-tool-trace-1.png`.
- Evidence path or archive reference is added to
  `docs/publication/status/EVIDENCE.md`.

## Submission Attachments

- Product URL: `https://mcp.agentmemorylabs.com/publication/agentic-memory`
- Documentation URL: `https://mcp.agentmemorylabs.com/publication/docs/claude`
- Privacy URL: `https://mcp.agentmemorylabs.com/publication/privacy`
- Terms URL: `https://mcp.agentmemorylabs.com/publication/terms`
- Support URL: `https://mcp.agentmemorylabs.com/publication/support`
- DPA URL: `https://mcp.agentmemorylabs.com/publication/dpa`
- Icon asset: `D:\code\agentic-memory\docs\publication\assets\agent-memory-labs-icon.svg`
- Support matrix: `D:\code\agentic-memory\docs\publication\anthropic\SUPPORT_MATRIX.md`
- Usage examples: `D:\code\agentic-memory\docs\publication\anthropic\USAGE_EXAMPLES.md`
- Reviewer runbook: `D:\code\agentic-memory\docs\publication\anthropic\REVIEWER_RUNBOOK.md`
- Existing evidence archive:
  `G:\My Drive\kubuntu\agentic-memory\claude-mcp-evidence\evidence`
- Official Anthropic MCP directory form:
  `https://docs.google.com/forms/d/e/1FAIpQLSeafJF2NDI7oYx1r8o0ycivCSVLNq92Mpc1FPxMKSw1CzDkqA/viewform`

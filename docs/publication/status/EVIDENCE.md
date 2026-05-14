# Publication Evidence Ledger

Use this file to capture exact evidence links, dates, and artifacts as review and launch work progresses.

## OpenAI

- Submission packet complete: yes
- Submission date: `2026-04-19`
- Case ID: `TBD`
- Approval evidence: `TBD`
- Published listing URL: `TBD`
- Derived Codex distribution evidence: `TBD`
- Submission confirmation artifact: dashboard submission completed on
  `2026-04-19`; repo-local screenshots exist, but no archived review email/case
  reference is attached yet
- Review thread archive: `TBD`

## Anthropic

- Submission packet complete: yes
- Submission date: `TBD`
- Tracking reference: `TBD`
- Approval evidence: `TBD`
- Directory listing URL: `TBD`
- Submission confirmation artifact: `TBD`
- Review thread archive: `TBD`
- Existing local evidence archive:
  `G:\My Drive\kubuntu\agentic-memory\claude-mcp-evidence\evidence`
- Existing archived screenshots in that folder:
  - `add-to-chat.png`
  - `claude-code-auth-success.png`
  - `claude-request-to-use-tool.png`
  - `connectors-view.png`
  - `listing-tools.png`
  - `memory-retrieval.png`
  - `retrieval-plus-tool-trace-1.png`
  - `retrieval-plus-tool-trace.png`
- Live pre-submission checks on `2026-04-24`:
  - `https://mcp.agentmemorylabs.com/health` returned `200`
  - `https://mcp.agentmemorylabs.com/.well-known/oauth-authorization-server`
    returned OAuth metadata with authorization, token, and registration endpoints
  - `https://mcp.agentmemorylabs.com/mcp-claude/` returned the expected
    authenticated MCP challenge path
  - prior operator validation confirmed Claude custom connector OAuth login could
    complete with the reviewer account; archived screenshots/transcripts still
    need to be attached before submission
- Live pre-submission checks on `2026-04-27`:
  - `https://mcp.agentmemorylabs.com/health` returned `200`
  - `https://mcp.agentmemorylabs.com/publication/agentic-memory` returned `200`
  - `https://mcp.agentmemorylabs.com/publication/privacy` returned `200`
  - `https://mcp.agentmemorylabs.com/publication/terms` returned `200`
  - `https://mcp.agentmemorylabs.com/publication/support` returned `200`
  - `https://mcp.agentmemorylabs.com/publication/dpa` returned `200`
  - OAuth authorization-server metadata returned `200` with authorization,
    token, and registration endpoints
  - OAuth protected-resource metadata returned `200` with scope `mcp:tools`
  - `GET https://mcp.agentmemorylabs.com/mcp-claude/` returned `401` with the
    expected OAuth Bearer challenge and `x-agentic-memory-mcp-surface: claude`
  - `HEAD https://mcp.agentmemorylabs.com/mcp-claude/` differed by client:
    `curl.exe -I` returned the expected `401` challenge, while PowerShell
    `Invoke-WebRequest -Method Head` returned `500`; use `GET` as canonical
    submission evidence until HEAD behavior is consistent
  - current repo public contract is 10 tools, including
    `list_project_and_repo_ids`
- Post-deploy Anthropic smoke checks on `2026-04-27`:
  - production VM checkout fast-forwarded to commit `4fab893`
  - `am-server` restarted successfully under `systemd`
  - `am-server` process active on `http://127.0.0.1:8765`
  - startup logs showed research and conversation pipelines warmed successfully
  - public `https://mcp.agentmemorylabs.com/health` returned `200`
  - public OAuth authorization-server metadata returned `200`
  - public OAuth protected-resource metadata returned `200`
  - `curl -i https://mcp.agentmemorylabs.com/mcp-claude/` returned `401`
    with `WWW-Authenticate` pointing to
    `https://mcp.agentmemorylabs.com/.well-known/oauth-protected-resource`
  - public Claude MCP headers included
    `x-agentic-memory-mcp-surface: claude` and
    `x-agentic-memory-mcp-auth-surface: mcp_public`
  - authenticated `/health/mcp-surfaces` check on the VM reported Claude
    surface `/mcp-claude`, streamable HTTP transport, 10 tools, matching tool
    names, and complete annotation coverage

## Shared

- Publication/legal routes implemented in code: yes
- Publication/legal routes confirmed live on public host: `2026-04-19`
- OAuth auth posture chosen: yes
- OAuth implementation complete: yes for the public OpenAI review surface
- Reviewer/demo/test accounts provisioned: yes
- Launch gate closure date: `TBD`
- Launch gate closure evidence: `TBD`

## Notes

- Add exact URLs, screenshots, approval emails, case ids, and verification timestamps here as they are produced.
- This file is the evidence index for `W15-PUB-07`; gate state lives in `LAUNCH_GATE.md`.
- Real OpenAI pre-submission milestones completed on `2026-04-19`:
  - domain verification succeeded for `mcp.agentmemorylabs.com`
  - tool scan succeeded against `https://mcp.agentmemorylabs.com/mcp-openai/`
  - reviewer screenshots, icon, tool annotations, test cases, and example
    prompts were prepared and used in the dashboard submission flow

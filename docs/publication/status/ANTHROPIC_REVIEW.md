# Anthropic Review Status

Wave:

- `w15-public-plugin-publication`

Official task:

- `W15-PUB-07`

## Current Status

- Submission state: not submitted
- Review state: pre-submission validation
- Listing state: not listed

## Preconditions

- `W15-PUB-04` Anthropic submission packet: complete
- `W15-PUB-06` top-level integration: complete
- Stable publication URLs:
  - confirmed live on `https://mcp.agentmemorylabs.com`
- Public auth posture:
  - primary reviewer path: OAuth 2.0 authorization code flow with PKCE
  - fallback path: bearer API key via `AM_SERVER_PUBLIC_MCP_API_KEYS`
  - implementation: complete and live on the hosted public MCP surface

## Submission Metadata

- Submission owner: `TBD`
- Canonical MCP endpoint: `https://mcp.agentmemorylabs.com/mcp-claude`
- Submission date: `TBD`
- Tracking reference: `TBD`
- Claimed supported surfaces: `Claude.ai, Claude Desktop, and Claude Code if the final deployed smoke check still matches archived evidence`
- Support matrix: `docs/publication/anthropic/SUPPORT_MATRIX.md`
- Evidence checklist: `docs/publication/anthropic/EVIDENCE_CHECKLIST.md`
- Review URL: `TBD`
- Final directory listing URL: `TBD`

## Activity Log

- 2026-04-12: tracker created for `W15-PUB-07`
- 2026-04-12: packet dependencies confirmed complete (`W15-PUB-04`, `W15-PUB-06`)
- 2026-04-14: `backend.agentmemorylabs.com` and `mcp.agentmemorylabs.com`
  verified live; public legal pages and `/health` reachable
- 2026-04-14: dedicated public MCP reviewer-key path configured through
  `AM_SERVER_PUBLIC_MCP_API_KEYS`
- 2026-04-24: shifted publication focus to Anthropic while OpenAI remains in
  review. Live checks confirmed `https://mcp.agentmemorylabs.com/health`,
  OAuth authorization-server metadata, and the `/mcp-claude/` auth challenge
  are reachable. Prior operator validation showed Claude custom connector auth
  can complete with the `reviewer` OAuth account, but screenshots/examples still
  need to be archived before submission.
- 2026-04-27: live public URL checks reconfirmed `/health`, publication/legal
  pages, OAuth authorization-server metadata, protected-resource metadata, and
  `GET /mcp-claude/` auth challenge. Corrected packet language from stale
  nine-tool wording to the current 10-tool public contract, including
  `list_project_and_repo_ids`. `GET /mcp-claude/` is the canonical auth-gate
  evidence because HEAD behavior differs across clients.
- 2026-04-27: production VM checkout fast-forwarded to commit `4fab893`,
  `am-server` restarted under `systemd`, public health/OAuth/auth-gate checks
  passed, and authenticated `/health/mcp-surfaces` reported the Claude surface
  as streamable HTTP with 10 matching tools and complete annotation coverage.
- Next update: replace the placeholders in `Submission Metadata` immediately after submission

## Evidence Links

- Submission confirmation email or screenshot: `TBD`
- Review thread or ticket export: `TBD`
- Approval email: `TBD`
- Directory listing page: `TBD`
- Local evidence archive:
  `G:\My Drive\kubuntu\agentic-memory\claude-mcp-evidence\evidence`

## Required Evidence

- Anthropic submission packet finalized
- Minimum three usage examples finalized
- Reviewer/test account prepared
- OAuth callback allowlist configured if auth is enabled
- Public reachability confirmed from Anthropic-compatible paths
- Approval evidence archived
- Final directory listing URL recorded

## Blocking Items

- final evidence image selection for the submission form not complete
- official Anthropic directory form not submitted
- reviewer/test packet not finalized
- final post-deploy smoke check still needed before claiming Claude Code support

## Next Action

- Deploy the latest public MCP changes, select the cleanest archived evidence
  screenshots, then submit the remote MCP connector through Anthropic's
  directory form and record the tracking reference here.

## Notes

- Streamable HTTP is required.
- IP allowlisting alone is not a sufficient basis to claim Claude Code support.

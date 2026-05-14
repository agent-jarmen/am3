# Anthropic Remote MCP Submission Form Draft

Current as of April 27, 2026.

Use this as the working copy for the official Anthropic remote MCP directory
submission. Do not put reviewer passwords or bearer keys in this file; provide
credentials through the submission form's private reviewer-account field.

## Server Basics

- Server name: `Agent Memory Labs`
- Short tagline: `Graph-backed, time-aware memory for Claude`
- Remote MCP server URL: `https://mcp.agentmemorylabs.com/mcp-claude/`
- Transport protocol: `Streamable HTTP`
- Authentication: `OAuth 2.0 authorization code flow with PKCE`
- Default OAuth scope: `mcp:tools`
- Dynamic client registration URL: `https://mcp.agentmemorylabs.com/oauth/register`
- Authorization URL: `https://mcp.agentmemorylabs.com/oauth/authorize`
- Token URL: `https://mcp.agentmemorylabs.com/oauth/token`

## Description

Agent Memory Labs gives Claude a graph-backed, time-aware external memory layer
for saved research, prior conversations, and ongoing project context. It helps
Claude recover past decisions, surface related context, and trace how ideas
evolved over time. It is built for long-running projects where continuity
matters, helping users reconnect the right context, insights, and decision
history instead of starting over each session.

## Capabilities

- Search saved research memory
- Recover prior conversation context
- Reconstruct project decisions and next steps
- Inspect indexed project knowledge
- Save explicit research findings or conversation notes for later recall

## Public Tool List

- `search_codebase`
- `get_file_dependencies`
- `trace_execution_path`
- `search_all_memory`
- `list_project_and_repo_ids`
- `search_web_memory`
- `memory_ingest_research`
- `search_conversations`
- `get_conversation_context`
- `add_message`

## Safety Posture

- Read-only tools:
  - `search_codebase`
  - `get_file_dependencies`
  - `trace_execution_path`
  - `search_all_memory`
  - `list_project_and_repo_ids`
  - `search_web_memory`
  - `search_conversations`
  - `get_conversation_context`
- State-changing tools:
  - `memory_ingest_research`
  - `add_message`
- No money movement, cryptocurrency transfer, investment trading, ads, adult
  content, or AI image/video/audio generation.
- The connector operates on Agent Memory Labs' own backend and stored user
  memory surfaces.

## Public Links

- Product/docs: `https://mcp.agentmemorylabs.com/publication/agentic-memory`
- MCP server documentation: `https://mcp.agentmemorylabs.com/publication/docs/claude`
- Privacy policy: `https://mcp.agentmemorylabs.com/publication/privacy`
- Terms: `https://mcp.agentmemorylabs.com/publication/terms`
- Support: `https://mcp.agentmemorylabs.com/publication/support`
- DPA: `https://mcp.agentmemorylabs.com/publication/dpa`

## Reviewer Account

- Username: `reviewer`
- Password: provide privately in the submission form, not in repo-tracked docs
- Account requirement language: `A free reviewer/demo account is provided for
  Anthropic review. Production users will connect their own Agent Memory Labs
  account or workspace.`

## Tested Surfaces

- Claude.ai: `archived evidence available for final submitter review`
- Claude Desktop custom connector: `archived evidence available for final
  submitter review`
- Claude Code: `direct OAuth and retrieval evidence archived; claim only after
  final hosted deployment smoke check`

## Evidence Archive

- Local archive path: `G:\My Drive\kubuntu\agentic-memory\claude-mcp-evidence\evidence`
- Useful existing files:
  - `claude-code-auth-success.png`
  - `retrieval-plus-tool-trace.png`
  - `retrieval-plus-tool-trace-1.png`
  - `memory-retrieval.png`
  - `connectors-view.png`
  - `listing-tools.png`
  - `add-to-chat.png`
  - `claude-request-to-use-tool.png`

## Evidence Still Needed Before Submit

- Select the cleanest archived screenshots for the form.
- Re-run the final hosted smoke checks after deploying the latest code.
- Final check that tool annotations/titles still match the live scanned tool list.

## Official Form

- MCP directory submission form:
  `https://docs.google.com/forms/d/e/1FAIpQLSeafJF2NDI7oYx1r8o0ycivCSVLNq92Mpc1FPxMKSw1CzDkqA/viewform`

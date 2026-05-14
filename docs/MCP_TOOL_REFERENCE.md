# MCP Tool Reference

This document describes the primary MCP surfaces exposed by the current server implementation.

## Core code-memory tools

- `search_codebase(query, limit=5, domain="code")`
  Searches code or git-aware memory depending on `domain`.

- `get_file_dependencies(file_path, domain="code")`
  Returns imports and dependents for a file.

- `identify_impact(file_path, max_depth=3, domain="code")`
  Returns transitive impact information for a file.

- `get_file_info(file_path, domain="code")`
  Returns structure and metadata for a file.

- `trace_execution_path(start_symbol, max_depth=2, force_refresh=False, repo_id=None)`
  Traces one function's likely execution neighborhood on demand. This is the
  preferred behavioral exploration path now that normal indexing stops after
  structural graph construction instead of building repo-wide `CALLS` by default.

## Code-memory behavior model

The code-memory system now has two separate layers:

- structural graph
  - built by normal `index` and `watch`
  - includes files, entities, chunks, and imports
- behavioral tracing
  - built only when requested
  - uses `trace_execution_path(...)`

The older repo-wide analyzer-backed `CALLS` path still exists, but it is now an
explicit experimental CLI workflow:

- `agent-memory build-calls`

## Research-memory tools

- `memory_ingest_research(...)`
  Stores research reports or findings into research memory.

- `search_web_memory(query, limit=5, as_of=None)`
  Searches research memory through the temporal-first retrieval contract.

- `brave_search(query, count=5, freshness=None)`
  Executes Brave Search without ingesting by default.

## Conversation-memory tools

- `search_conversations(query, project_id=None, role=None, limit=10, as_of=None)`
  Searches conversation memory through the temporal-first retrieval contract.

- `get_conversation_context(session_id, turn_index, as_of=None)`
  Returns the local context window around a turn.

- `add_message(...)`
  Ingests a conversation turn directly through the MCP layer.

## Unified Phase 10 tool

- `search_all_memory(query, limit=10, project_id=None, as_of=None, modules=None)`
  Runs unified cross-module retrieval across:
  - code
  - web research
  - conversation

### Normal behavior

- code results come from the existing code graph search
- web and conversation results keep their temporal-first behavior
- one module can fail without suppressing healthy modules

### `modules` filter

Optional comma-separated subset:

- `code`
- `web`
- `conversation`

Examples:

- `modules="code,web"`
- `modules="conversation"`

### Failure behavior

- hosted/public research, conversation, and unified retrieval require the
  temporal bridge; if SpacetimeDB or the bridge is unavailable, those surfaces
  should fail closed instead of silently returning baseline-only results
- non-temporal provider failures may still use deterministic local fallbacks
  where the API explicitly documents that behavior
- partial module failures are returned as warnings or `errors`, not hidden as
  successful temporal retrieval

## REST parity

Phase 10 added REST parity for unified search:

- `GET /search/all`

This endpoint mirrors the unified normalized result contract used by `search_all_memory`.

## Request correlation

`am-server` now emits an `X-Request-ID` header. That request id is also propagated into structured fallback logs for the REST path.

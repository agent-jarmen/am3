# Agentic Memory MCP Guidance

## Healthcare Experiment Host And Dashboard Data Path

For healthcare / Synthea benchmark work, keep the entire experiment and
dashboard data path on the Hetzner experiment host. Do **not** default to
Windows or `m26-vm` for experiment execution, scoring, Postgres loading, or
dashboard deployment.

Canonical flow:

- run healthcare experiments on Hetzner
- score result JSON files on Hetzner
- normalize/load dashboard data into the Hetzner-local Postgres
- serve/deploy the healthcare dashboard from Hetzner
- treat Windows copies as optional backup/review artifacts, not the live
  dashboard source of truth

The local refresh command on Hetzner is:

```bash
cd /root/agentic-memory
python3 experiments/healthcare/dashboard/refresh_dashboard.py
```

### Healthcare Multi-Machine Git Sync

Keep healthcare experiment code synchronized across three places:

- local Windows clone: `D:\code\agentic-memory`
- private GitHub remote: `https://github.com/jarmen423/agent-memory-hosted.git`
- Hetzner experiment clone: `/root/agentic-memory`

Code, scripts, dashboard UI/backend files, schemas, and docs should be
committed to private `origin/main`. Generated healthcare artifacts should not be
committed. Keep result JSON/CSV files, dashboard generated CSVs, and raw task
fixtures VM-local unless the user explicitly asks to version a small fixture.

When the Hetzner clone cannot fetch the private HTTPS remote directly, sync
from Windows with a git bundle:

```powershell
git bundle create D:\code\agentic-memory-main.bundle main
scp D:\code\agentic-memory-main.bundle experiments:/tmp/agentic-memory-main.bundle
ssh experiments "cd /root/agentic-memory && git fetch /tmp/agentic-memory-main.bundle +main:refs/remotes/origin/main && git switch -C main refs/remotes/origin/main"
```

After a VM sync, rebuild or restart only the affected healthcare services, then
verify both clones:

```powershell
git status --short --branch
ssh experiments "cd /root/agentic-memory && git status --short --branch && systemctl is-active healthcare-dashboard"
```

If the VM has dirty or untracked files, classify them before cleanup:

- commit real code/docs to private `origin/main`
- preserve or back up dirty VM files under `/tmp` before overwriting them
- hide generated artifacts in each clone's `.git/info/exclude`
- do not use `git reset --hard` or destructive checkout commands unless the
  user explicitly approves or the equivalent code is already committed and
  backed up

Why this matters:

- the healthcare benchmark data, Neo4j, SpacetimeDB, Postgres, and dashboard
  deployment are colocated on Hetzner
- copying results back to Windows should not be required for live scoring or
  dashboard updates
- `m26-vm` is a separate GCP machine for other project work and is not the
  healthcare experiment host

When exploring this codebase, prefer using the `agentic-memory` MCP tools over native tools when they can answer the question faster or with better repo context.

## Agentic Memory MCP Tools

### Tool List

- `search_codebase`
- `get_file_dependencies`
- `get_git_file_history`
- `get_commit_context`
- `identify_impact`
- `get_file_info`
- `trace_execution_path`
- `search_all_memory`
- `search_conversations`
- `get_conversation_context`
- `search_web_memory`
- `memory_ingest_research`
- `create_memory_entities`
- `create_memory_relations`
- `add_memory_observations`
- `delete_memory_entities`
- `delete_memory_relations`
- `delete_memory_observations`
- `search_memory_nodes`
- `read_memory_graph`
- `backfill_memory_embeddings`
- `create_project`
- `project_status`
- `project_list`
- `project_focus`
- `project_unfocus`
- `project_isolate`
- `project_unisolate`
- `project_write`
- `project_clear`

### Tool Descriptions

| Tool | Description |
|------|-------------|
| `search_codebase(query, limit, domain)` | Semantically search the codebase for functionality using vector similarity. Supports `code`, `git`, and `hybrid` domains. |
| `get_file_dependencies(file_path)` | Returns files this file imports and files that import this file. Useful for understanding upstream and downstream dependencies. |
| `get_git_file_history(file_path, limit)` | Returns commit history for a file from the git graph domain. |
| `get_commit_context(sha, include_diff_stats)` | Returns detailed metadata and optional diff stats for a commit SHA. |
| `identify_impact(file_path, max_depth)` | Identifies the blast radius of changes to a file by returning transitive dependents organized by depth. |
| `get_file_info(file_path)` | Returns detailed file info including defined functions, classes, and direct import relationships. |
| `trace_execution_path(start_symbol, max_depth)` | Traces one function's likely execution path on demand instead of relying on a repo-wide call graph. |
| `search_all_memory(query, limit, modules)` | Searches across code, git, web research, and conversation memory in one combined result set. |
| `search_conversations(query, limit)` | Searches stored conversation history for relevant prior exchanges. |
| `get_conversation_context(query, limit)` | Retrieves the most relevant prior conversation context bundle for the current task. |
| `search_web_memory(query, limit)` | Searches previously ingested research and web findings. |
| `memory_ingest_research(content, title, type, findings, citations, ...)` | Saves research findings and reports into persistent memory for later retrieval. |
| `create_memory_entities(entities)` | Creates or updates repo-scoped concept or decision nodes for agent-authored durable memory. |
| `create_memory_relations(relations)` | Creates typed relations between memory entities such as `DEPENDS_ON`, `DECIDES`, or `RELATES_TO`. |
| `add_memory_observations(observations)` | Appends additional observations to an existing memory entity without replacing prior observations. |
| `delete_memory_entities(entity_names)` | Deletes memory entities by name from the repo-scoped memory graph. |
| `delete_memory_relations(relations)` | Deletes typed relations between existing memory entities. |
| `delete_memory_observations(observations)` | Removes specific observations from existing memory entities. |
| `search_memory_nodes(query, limit)` | Searches the writable memory graph for abstract concepts, design decisions, and stored observations. |
| `read_memory_graph()` | Returns a summary snapshot of the current repo-scoped memory graph. |
| `backfill_memory_embeddings(limit, only_missing)` | Regenerates embeddings for memory entities, mainly for repair or migration workflows. |
| `create_project(repo_id, display_name)` | Register a new project (`repo_id`) marker in the graph. Required before `project_focus` / `project_isolate` / `project_write` will accept the id (prevents typo-tagged memory). Idempotent. |
| `project_status()` | Show current session scopes (focus, isolate, write_target) plus known projects and the resolved write target. Backed by the `resource://agentic-memory/active-scopes` MCP resource. |
| `project_list()` | List every `repo_id` known to the shared graph (from memory nodes plus explicit `:Project` markers). |
| `project_focus(repo_ids)` | Soft ranking hint: prefer results from these projects. Validates ids against `project_list`. **Informational only today — retrieval wiring is gated on the research in `.planning/research/FOCUS-RANKING.md`.** |
| `project_unfocus(repo_id)` | Remove one project from focus or, when omitted, clear the entire focus list. |
| `project_isolate(repo_ids)` | Hard read filter: `search_*` tools only see results tagged with these `repo_id`s. |
| `project_unisolate()` | Remove the isolation filter. |
| `project_write(repo_id)` | Pin the write target: all new memory ingests tag this `repo_id`. Empty clears the pin. Required for OpenClaw (no workspace root to auto-detect from). |
| `project_clear()` | Reset all three scopes to defaults in one call. |

## Project Scopes (slash commands and state)

The server maintains three session-level scopes in
`src/agentic_memory/mcp_workspace.py` (`ActiveScopes`): **focus**,
**isolate**, **write_target**. They are separate on purpose:

- **focus** is a soft ranking hint (not yet wired into retrieval — see
  `.planning/research/FOCUS-RANKING.md` for why it was punted).
- **isolate** is a hard filter on reads and automatic context injection.
- **write_target** decides which `repo_id` new memory is tagged with.

Scope state lives in-process and resets with the MCP server. Every scope
tool (and the `resource://agentic-memory/active-scopes` resource) returns
the same snapshot shape so status-line UIs can render without branching.

**OpenClaw write safety:** when `CODEMEMORY_CLIENT=openclaw` is set and no
explicit `project_id` / `write_target` is active, write tools raise
`WriteTargetUnresolved` instead of silently falling back to the launch
directory. Ask the user to call `project_write` (or `create_project` first
for a brand-new id) before re-trying the write.

**Single Neo4j, partitioned by `repo_id`:** graph and pipeline caches in
`mcp_workspace.py` are now process-wide singletons (not per-path), and
`Config.get_neo4j_config()` reads a single shared source (env vars >
`DEFAULT_CONFIG`). Legacy per-repo `config.json` Neo4j overrides trigger a
one-time warning. Data is partitioned inside that single instance by
`repo_id` rather than by connecting to multiple Neo4j endpoints.

## Memory Graph

1. **Agentic Memory (`agentic-memory` MCP):** Tracks code structure, git history, research memory, conversation memory, and a writable repo-scoped concept graph through a shared Neo4j-backed retrieval surface.

---
> TODO: Healthcare public-dataset experiment planning lives in `D:\code\agentic-memory\docs\research\healthcare-experiments\README.md`. Before trying to run any MIMIC-backed work, verify whether PhysioNet / MIMIC access is approved and configured on this machine; as of 2026-04-14, no repo-local or user-home credentials or downloaded dataset directories were found.
>
> TODO: Managed hosted publication is now live at `https://backend.agentmemorylabs.com` and `https://mcp.agentmemorylabs.com`. OpenAI submission was sent on 2026-04-19 after real ChatGPT validation, domain verification, tool scan, screenshots, reviewer prompts, and submission assets were completed. Before claiming publication is complete, capture the OpenAI case/reference and approval evidence, run real Claude validations against the public MCP surfaces, and update `docs/publication/status/*` with real approval/listing evidence.
>
> TODO: Treat temporal retrieval as a product contract on hosted/public research and conversation surfaces. If a future change reintroduces silent `dense_only` degradation on those paths, fix the architecture and health/readiness reporting before changing marketplace copy.
## Desktop Shell Workspace Routes Are Local

As of the workspace-canvas/Ladybug integration work, the desktop_shell serves
all `/api/workspace/*` routes **locally** through `WorkspaceStore` rather than
proxying them to the backend. This is intentional:

- Workspace assets (notes, boards, graph data) are filesystem-based under
  `~/.agentic-memory/workspace-store`.
- A lightweight backend (e.g. a Ladybug Sprite) may not implement `/workspace/*`.
- The workspace UI must stay usable regardless of backend capability.

**What this means for agents:**

- `desktop_shell/workspace_routes.py` contains the local workspace router.
- `desktop_shell/app.py` mounts it with `app.include_router(..., prefix="/api")`.
- If you add new workspace endpoints, add them to `workspace_routes.py`, not as
  proxied routes in `app.py`.
- If you change `WorkspaceStore` method signatures, update both
  `workspace_routes.py` and `src/am_server/routes/workspace.py` (the backend
  still uses the same store for self-hosted mode).
- For the full workspace feature inventory, Obsidian comparison, and restoration
  guide, see `docs/WORKSPACE_PRODUCT_GUIDE.md`.

**Bootstrap timeout:** the Ladybug `/health/onboarding` endpoint is slow
(6–14s). `_fetch_backend_onboarding_contract` uses a 30s timeout. Do not
reduce this without testing against the live Sprite.

## Sprites (sprites.dev)

**Sprites are microVMs from [sprites.dev](https://sprites.dev), NOT traditional
servers you SSH into.** They are persistent, hardware-isolated Linux environments
managed exclusively via HTTP/WebSocket API.

### Our Sprite

- **URL:** `https://ladybug-binjk.sprites.app`
- **Sprite name:** `ladybug-binjk` (managed via `api.sprites.dev`)
- **Service:** `am_server` on port 8080
- **Checkout:** `/srv/agentic-memory-ladybug-mcp`
- **Process:** `am_server.server` (PID varies)

### Critical: No SSH Access

**Never try to SSH into a Sprite.** Use the Sprites API instead:

- **Exec commands:** WebSocket to `/v1/sprites/{name}/exec`
- **Read/write files:** `GET/PUT /v1/sprites/{name}/fs/{path}`
- **Manage services:** `/v1/sprites/{name}/services/{service}`
- **Restart processes:** Exec API (`systemctl restart`, `pkill`, etc.)

### Deploying Code to a Sprite

Since the Sprite cannot fetch private HTTPS remotes directly, use git bundles:

```powershell
# On Windows (local)
git bundle create D:\code\agentic-memory-main.bundle main

# Upload bundle via Sprites Filesystem API or SDK, then exec:
cd /srv/agentic-memory-ladybug-mcp
git fetch /tmp/agentic-memory-main.bundle +main:refs/remotes/origin/main
git switch -C main refs/remotes/origin/main
systemctl restart am-server  # or pkill + restart
```

Alternatively, use the **Sprites Python/JS SDK** or **Filesystem API** to write
files directly without git.

### Docs & SDKs

- Main docs: https://docs.sprites.dev/
- API reference: https://sprites.dev/api
- SDKs: Go, JavaScript, Python, Elixir
- Auth: `SPRITE_TOKEN` Bearer token on `api.sprites.dev`

---
# Agentic Memory Repo Guide For Agents

This file is the repo-local operating guide for coding agents working inside
`D:\code\agentic-memory`.

It is intentionally practical. Use it to answer:

- what this repo currently is
- which product paths are primary vs secondary
- where the important code and docs live
- how to run Agentic Memory against this repository itself
- which assumptions are safe and which ones are not

---

## 1. Current Product Shape

Agentic Memory is a multi-domain memory system for AI agents. The same project
currently exposes three related but distinct surfaces:

1. **Core code/research/conversation memory CLI + MCP**
   - Python package: `agent-memory-labs`
   - Console command: `agent-memory`
   - Main code: `src/agentic_memory`
   - Purpose: index repositories, ingest research/conversation memory, expose
     retrieval tools over MCP and CLI
2. **Hosted/self-hosted backend for client integrations**
   - Main code: `src/am_server`
   - Purpose: REST/OpenClaw-facing backend used by plugins and future hosted
     clients
3. **OpenClaw plugin**
   - Package: `packages/am-openclaw`
   - npm package name: `agentic-memory-openclaw`
   - Runtime plugin id: `agentic-memory`

The important product distinction right now:

- **Managed hosted beta** is the preferred user-facing path
- **Self-hosted full stack** remains supported as the operator path

Do not blur those two paths in docs or implementation.

---

## 2. Architecture Boundaries That Matter

Keep this boundary clear in code and docs:

- client/plugin/app -> talks to backend URL
- backend (`am-server`) -> talks to Neo4j, SpacetimeDB temporal services,
  provider APIs, and product state
- databases/providers are backend concerns, not end-user plugin concerns

### Hosted Tenant Isolation Boundary

For hosted/public MCP and managed backend work, keep these identifiers separate:

- `account_id` is the account/tenant security boundary.
- `workspace_id` is an application/session concept inside an account.
- `project_id` is an optional in-account memory/project filter.

Never use `project_id` to separate users or accounts. Never use `workspace_id`
to decide hosted physical graph routing. Public MCP must fail closed unless the
authenticated context resolves an `account_id`, and every public read/write path
must pass that `account_id` to Neo4j, SpacetimeDB/temporal, and product-state
visibility checks before applying any optional `project_id` filter.

If you change hosted tenant routing, auth, deployment env vars, or Memory node
MERGE keys, also check the Neo4j schema constraints. In particular, hosted
Memory uniqueness must remain account-aware:

```cypher
FOR (m:Memory) REQUIRE (m.account_id, m.source_key, m.content_hash) IS UNIQUE
```

Run the tenant-isolation guardrail tests before claiming the change is safe:

```powershell
.\.venv-agentic-memory\Scripts\python.exe -m pytest tests/test_public_mcp_tenant.py tests/test_connection.py tests/test_neo4j_routing.py tests/test_deployment_contracts.py -q
.\.venv-agentic-memory\Scripts\python.exe -m pytest tests/test_am_server.py -q -k "public_mcp or public_oauth or onboarding or bootstrap"
```

For OpenClaw specifically:

- normal users should think in terms of:
  - install plugin
  - run `doctor`
  - run `setup`
  - connect to hosted or self-hosted backend
- they should **not** need to reason about Neo4j, SpacetimeDB, or Grafana to
  use the managed path

---

## 3. Repo Areas

### Core memory package

- `D:\code\agentic-memory\src\agentic_memory`
  - CLI, code graph indexing, research/chat ingest, MCP server, product-state helpers

### Hosted/self-hosted backend

- `D:\code\agentic-memory\src\am_server`
  - FastAPI backend for `/health`, `/metrics`, `/openclaw/*`, onboarding contract,
    auth, and hosted/self-hosted integration logic

### OpenClaw plugin

- `D:\code\agentic-memory\packages\am-openclaw`
  - install/setup/doctor UX and OpenClaw-facing client integration

### Desktop shell

- `D:\code\agentic-memory\desktop_shell`
  - lightweight local control plane / browser-based shell

### Planning

- `D:\code\agentic-memory\.planning`
  - active execution registry, phases, handoffs, roadmap

### Docs

- `D:\code\agentic-memory\README.md`
  - broad product overview and primary quickstart
- `D:\code\agentic-memory\docs\INSTALLATION.md`
  - installation guide across product surfaces
- `D:\code\agentic-memory\docs\SETUP_FULL_STACK.md`
  - self-hosted/operator full-stack setup
- `D:\code\agentic-memory\docs\TROUBLESHOOTING.md`
  - common failures and repair steps
- `D:\code\agentic-memory\docs\PRODUCT_DOGFOODING.md`
  - repeatable local validation loop
- `D:\code\agentic-memory\docs\openclaw\`
  - OpenClaw-specific quickstart, deployment, beta ops, support, marketplace

---

## 4. Primary Documentation Paths

When updating docs, keep these paths aligned:

### Managed hosted beta

- `D:\code\agentic-memory\docs\INSTALLATION.md`
- `D:\code\agentic-memory\docs\openclaw\guides\PRIVATE_BETA_QUICKSTART.md`
- `D:\code\agentic-memory\docs\openclaw\DEPLOYMENT_RUNBOOK.md`

### Self-hosted/operator path

- `D:\code\agentic-memory\docs\SETUP_FULL_STACK.md`
- `D:\code\agentic-memory\docs\TROUBLESHOOTING.md`
- `D:\code\agentic-memory\docs\PRODUCT_DOGFOODING.md`

### Public plugin/publication path

- `D:\code\agentic-memory\docs\PUBLIC_PLUGIN_SURFACES.md`
- `D:\code\agentic-memory\docs\publication\`

If behavior changes, update the docs in all affected paths rather than leaving
stale parallel stories.

---

## 5. Running Agentic Memory On This Repository

This repo already contains a local repo config:

- `D:\code\agentic-memory\.codememory\config.json`

That means this repository is already initialized for code memory. You should
normally **not** re-run `agent-memory init` unless you intentionally want to
replace the local config.

### Local prerequisites for code-memory commands

The current local config expects:

- Neo4j at `bolt://localhost:7687`
- username `neo4j`
- password `password`

It currently defaults the code embedding module to Gemini:

- provider: `gemini`
- model: `gemini-embedding-2-preview`

### Windows local command flow for this repo

From `D:\code\agentic-memory`:

```powershell
docker compose up -d neo4j
.\.venv-agentic-memory\Scripts\python.exe -m agentic_memory.cli status --json
.\.venv-agentic-memory\Scripts\python.exe -m agentic_memory.cli index --json
```

Why these commands use the venv Python directly:

- `agent-memory` may not be on `PATH` on this machine
- `python -m agentic_memory.cli ...` avoids shell-path ambiguity

### Expected local states

- if Neo4j is down:
  - `status` fails with a connection error to `localhost:7687`
- if Neo4j is up but the repo has never been indexed:
  - `status` returns zero-ish counts
- if indexing is configured but no embedding key is available:
  - `index` may fail once the pipeline reaches embedding generation

### Do not assume these commands are cheap

- `index` can take time on a repo this size
- `watch` is long-running
- `build-calls` is explicitly experimental

Use:

- `status` for a quick state check
- `index` for one-time ingest
- `watch` only when you intentionally want a foreground long-running observer

---

## 6. Backend And OpenClaw Reality

For the current OpenClaw integration:

- plugin package install surface:
  - `openclaw plugin install agentic-memory-openclaw`
  - some OpenClaw hosts may expose `plugins install`; docs should call out host-version differences when relevant
- runtime config/setup surface:
  - `openclaw agentic-memory doctor`
  - `openclaw agentic-memory setup`
- backend truth source:
  - `GET /health/onboarding`

The backend currently distinguishes:

- backend reachable
- setup ready
- capture-only ready
- augment-context ready

Do not describe plain `/health` success as if setup is complete.

---

## 7. Deployment Modes

### Managed hosted beta

- preferred default story
- backend operated by us
- databases/provider keys operated by us
- user mainly needs:
  - plugin install
  - backend URL
  - API key

### Self-hosted full stack

- supported operator path
- operator runs:
  - Neo4j
- SpacetimeDB temporal services
  - `am-server`
  - plugin against their backend URL

### Not a first-class mode right now

Do not frame this as a standard supported mode:

- hosted FastAPI + customer-managed databases

That may become an advanced exception later, but it should not shape the main
docs or onboarding defaults now.

---

## 7.1 Publication Snapshot (2026-04-14)

Current managed-hosted/publication reality:

- backend origin
  - `https://backend.agentmemorylabs.com`
  - published from the existing GCP VM through Cloudflare Tunnel
- public reviewer host
  - `https://mcp.agentmemorylabs.com`
  - fronted by the Cloudflare Worker in `deploy/cloudflare-public-edge`
- current live runtime shape
  - `am-server` runs directly on the VM under `systemd`
  - current live Neo4j target is loopback `bolt://127.0.0.1:7667` (same VM as
    `am-server`; remote Neo4j Browser on Tailscale uses `bolt://<vm-tailscale-ip>:7667`)
  - optional second Bolt graph for an allowlisted OpenClaw `workspace_id`
    (operator private DB): see
    `.planning/phases/17-openclaw-hosted-beta-and-dual-mode/NEO4J_WORKSPACE_ROUTING.md`
- current live verification already performed
  - `https://backend.agentmemorylabs.com/health`
  - `https://backend.agentmemorylabs.com/health/onboarding`
  - `https://mcp.agentmemorylabs.com/publication/agentic-memory`
  - `https://mcp.agentmemorylabs.com/publication/privacy`
  - `https://mcp.agentmemorylabs.com/health`
- current live reviewer auth posture
  - public MCP now supports OAuth 2.0 authorization code flow for the public
    OpenAI review surface
  - reviewer-key fallback still exists through `AM_SERVER_PUBLIC_MCP_API_KEYS`
  - docs must stay truthful about whether a given surface is using OAuth,
    bearer fallback, or both

Current publication blockers:

- wait for OpenAI review outcome and capture the review/case reference
- run a real Claude validation against `/mcp-claude`
- attach real OpenAI and Anthropic approval/listing evidence in
  `docs/publication/status/`

---

## 8. Common Local Assumptions To Avoid

Avoid these mistakes in code, docs, and testing:

- assuming `agent-memory` is on `PATH`
- assuming Neo4j is already running locally
- assuming `localhost:3000` belongs to SpacetimeDB
- assuming saved OpenClaw defaults are the same as the actual intended backend
- assuming plugin install implies backend readiness
- assuming managed and self-hosted docs can share one blended quickstart
- assuming the live public MCP auth story is already OAuth-based

Prefer explicitness:

- explicit backend URL
- explicit deployment mode
- explicit `STDB_URI`
- explicit note when a prompt default comes from saved config

---

## 9. Agent Editing Expectations In This Repo

When making non-trivial code changes:

- add or maintain structured docstrings
- add targeted comments before non-obvious logic
- keep code understandable to a future agent or beginner reader

When making documentation changes:

- keep the same command examples consistent across:
  - `README.md`
  - `docs/INSTALLATION.md`
  - `docs/TROUBLESHOOTING.md`
  - `docs/openclaw/*`
- include plain Windows paths in user-facing references when helpful
- prefer operational accuracy over aspirational wording

When running verification:

- prefer direct commands with real outputs over assumptions
- report blockers exactly
- do not claim local indexing or hosted flows work unless they were actually run

---

## 10. Quick Command Reference

### Core code-memory loop on this repo

```powershell
docker compose up -d neo4j
.\.venv-agentic-memory\Scripts\python.exe -m agentic_memory.cli status --json
.\.venv-agentic-memory\Scripts\python.exe -m agentic_memory.cli index --json
```

### Start backend locally

```powershell
.\.venv-agentic-memory\Scripts\dotenv.exe -f .env run -- .\.venv-agentic-memory\Scripts\python.exe -m am_server.server
```

### Start desktop shell locally

```powershell
.\.venv-agentic-memory\Scripts\python.exe -m desktop_shell --backend-url http://127.0.0.1:8765
```

### OpenClaw managed/self-hosted validation

```bash
openclaw agentic-memory doctor --hosted --backend-url https://backend.agentmemorylabs.com
openclaw agentic-memory doctor --self-hosted --backend-url http://127.0.0.1:8765
```

---

## 11. If You Need More Context

Read these first, in this order:

1. `D:\code\agentic-memory\README.md`
2. `D:\code\agentic-memory\docs\INSTALLATION.md`
3. `D:\code\agentic-memory\docs\TROUBLESHOOTING.md`
4. `D:\code\agentic-memory\docs\SETUP_FULL_STACK.md`
5. `D:\code\agentic-memory\docs\openclaw\README.md`
6. `D:\code\agentic-memory\docs\openclaw\DEPLOYMENT_RUNBOOK.md`

If the question is about planning and current intended direction, check:

- `D:\code\agentic-memory\.planning\STATE.md`
- `D:\code\agentic-memory\.planning\ROADMAP.md`
- `D:\code\agentic-memory\.planning\execution\tasks.json`

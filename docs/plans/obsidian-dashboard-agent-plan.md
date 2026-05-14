# Obsidian-Style Dashboard + Canvas + Agent Plan

Date: 2026-04-17
Last audited: 2026-05-07
Status: historical proposal, partially superseded by current first-party workspace implementation
Scope: turn the existing dashboard shell into a knowledge workspace with notes, canvas, and agent integrations

## 0. Current Implementation Audit

This document started as a research proposal. The current codebase has moved
past several early recommendations:

- `WorkspacePane` is the shared workspace surface for notes, boards, graph
  search, manual ingest, note editing, and canvas chat
- `App.tsx` now chooses between the OpenClaw shell and the first-party Agentic
  Memory workspace shell with `app=workspace`, `canvas=1`, and `board=...`
  URL state
- the editing canvas is the repo-owned `WorkspaceInfiniteCanvas` using the
  first-party `agentic_canvas` document shape, not React Flow, BlockSuite, or
  tldraw
- `workspace-agent.ts` provides binding labels for Agentic Memory vs OpenClaw
  shells; it is not yet a standalone autonomous agent runtime
- notes are mirrored into git-backed Markdown vaults by `WorkspaceStore`
- graph routes currently render local workspace-store neighborhoods; manual
  ingest does not yet project curated board slices into Neo4j

## 1. What we are trying to build

We want a new dashboard feature that feels closer to an Obsidian-style workspace:

- a document store that feels like a vault, not a CRM or metrics dashboard
- an infinite canvas for arranging notes, links, search results, and agent output
- a built-in first-party agent that can read and act on the workspace
- a clean way for outside agents to connect to the workspace without hard-coding to one AI vendor

This plan assumes we are extending the current repo rather than starting a brand-new product.

## 2. Current repo fit

The existing codebase already gives us a good shell to extend:

- `packages/am-dashboard/src/App.tsx`
  - the current React/Vite dashboard client
- `packages/am-dashboard/src/lib/api.ts`
  - the current browser-side API wrapper for shell proxy routes
- `desktop_shell/app.py`
  - the local FastAPI shell that serves the static UI and proxies `/api/*` requests
- `src/am_server/routes/dashboard.py`
  - the authenticated backend dashboard aggregation routes

Important current constraint:

- today the dashboard is an operator control plane for OpenClaw sessions, metrics, and workspaces
- it is not yet a note workspace or collaborative knowledge app

That means the cleanest path is:

- keep the existing dashboard as one top-level product area
- add a new knowledge-workspace domain beside it
- avoid replacing the current shell or forking the whole app around a third-party product

## 3. External research summary

### Closest open-source products

#### Logseq

Why it matters:

- Logseq is the closest product analogy to "open-source Obsidian-like notes"
- it is privacy-first, local-first, supports Markdown and Org-mode, and has a plugin API
- it also ships whiteboards

Why it is not the best base for this repo:

- core stack is mostly Clojure/ClojureScript and Electron, which is a poor fit for the current React + FastAPI shell
- license is AGPL-3.0, which is workable but heavier than necessary
- the newer DB version is still described as beta and warns that data loss is possible

Recommended use:

- use Logseq as product and import-compatibility reference
- do not use Logseq as the implementation base inside this repo

#### AFFiNE

Why it matters:

- AFFiNE is strong on docs + canvas + AI in one workspace
- it explicitly positions docs and whiteboard as merged
- it is local-first and self-hostable

Why it is not the best direct base for this repo:

- it is a large product, not a lightweight embeddable feature
- forking the whole app would fight the current shell/backend architecture
- it is more Notion/Miro-like than Obsidian-like

Recommended use:

- use AFFiNE as UX inspiration for richer doc-canvas interactions
- do not fork the entire app unless we choose to build a separate product surface

#### SilverBullet

Why it matters:

- very strong markdown-first, self-hosted, programmable model
- excellent reference for extension philosophy and user-owned content

Why it is not enough by itself:

- it is not the strongest canvas foundation for the feature we want

Recommended use:

- use as reference for "programmable markdown workspace" ideas

#### AppFlowy

Why it matters:

- mature AI workspace story
- self-hostable and active

Why it is a weak fit here:

- stack is Flutter + Rust, which is a poor fit for the current React/Vite dashboard
- it is more Notion/workspace OS than Obsidian-style vault + canvas

Recommended use:

- treat as market reference, not implementation base

### Lower-level implementation candidates

#### React Flow

Why it matters:

- purpose-built for node-based editors and interactive diagrams
- MIT licensed
- already aligned with React
- built-in dragging, zooming, panning, node and edge management

Fit:

- strongest choice for an Obsidian-style canvas MVP
- especially good if the canvas is note cards, links, queries, and agent nodes

#### BlockSuite

Why it matters:

- framework behind AFFiNE
- provides both `PageEditor` and `EdgelessEditor`
- same doc object can be attached to page mode and edgeless mode
- built for collaboration and document streaming
- framework-agnostic web components

Fit:

- strongest choice if we later want true doc/canvas fusion
- better as a v2 editor foundation than as the first shipping MVP if strict markdown-vault compatibility matters

#### tldraw

Why it matters:

- excellent infinite-canvas SDK
- very strong agent starter kits and extensibility

Why it is not my default recommendation here:

- production use requires their SDK license / license key
- that is an extra licensing and deployment constraint for an open-source-friendly feature path

## 4. Recommendation

### Product recommendation

Build this inside the current dashboard shell as a new feature area, not as a fork of Logseq or AFFiNE.

### Technical recommendation

Use a staged first-party approach:

- **MVP foundation**
  - markdown-first vault model
  - first-party `agentic_canvas` infinite canvas
  - current React/Vite dashboard as the host UI
  - current FastAPI shell and backend as the serving and auth boundary
- **V2 upgrade path**
  - add BlockSuite or another doc-native editor only if Markdown plus
    `@mdxeditor/editor` cannot support the document workflows we need
  - add a dedicated whiteboard engine only if freehand sketching becomes a
    separate product need

### Why this is the right tradeoff

- it preserves the repo's current architecture
- it keeps the storage model compatible with the "Obsidian-style document store" requirement
- it avoids a hard dependency on a monolithic upstream app
- it gives us a clean path to first-party and third-party agent access
- it avoids making tldraw or React Flow the canonical data model

## 5. Product shape

Suggested user-facing concept:

- rename the new area to something like `Workspace`, `Studio`, or `Knowledge`
- keep the existing operator dashboard as one section
- add a knowledge workspace section with:
  - note list / vault tree
  - note editor
  - canvas
  - agent panel
  - search / backlinks / graph / references

Suggested layout:

- left rail: vault tree, saved searches, tags, canvases
- center: note editor or canvas depending on selected asset
- right rail: first-party agent, context inspector, linked references, recent actions

## 6. Canonical data model

For the first version, keep the canonical user data model close to Obsidian:

- notes stored as `.md`
- canvas stored as `.canvas.json` or equivalent JSON document
- attachments stored as files in the vault
- frontmatter for note metadata when possible
- derived indexes stored separately for search, backlinks, embeddings, and graph traversal

Recommended domain objects:

- `Vault`
- `Note`
- `Canvas`
- `CanvasNode`
- `CanvasEdge`
- `Attachment`
- `Tag`
- `Backlink`
- `SavedSearch`
- `AgentConnection`
- `AgentRun`
- `AgentArtifact`

Important design decision:

- markdown files should be the user-portable source of truth for notes
- search indexes, embeddings, graph edges, and agent artifacts should be derived state
- do not make the first version dependent on a proprietary editor state that cannot round-trip back to markdown cleanly

## 7. Agent model

### First-party built-in agent

The built-in agent should have scoped actions, not blanket autonomy.

Suggested scopes:

- current selection
- current note
- current canvas
- current vault

Suggested first-party agent actions:

- summarize note
- extract tasks / decisions / entities
- create linked notes
- create canvas cards from note headings or search results
- clean up note structure
- answer questions using the current vault
- suggest related notes and backlinks
- create research bundles and pin them to canvas

Important product rule:

- agent writes should be explicit and reviewable
- every destructive or multi-file write should generate a diff or staged patch preview

### Third-party / user-provided agents

We should support outside agents through layered interfaces:

#### Layer 1: REST + streaming events

- simple CRUD and event APIs for notes, canvases, search, and agent runs
- easiest integration path for custom agents or internal scripts

#### Layer 2: MCP

- expose notes, canvases, selections, and search as MCP resources and tools
- this is already aligned with the repo and product direction
- good default interface for assistant-style agents and tool-calling models

#### Layer 3: A2A

- optional later bridge for agents that want agent-to-agent delegation semantics
- useful when a remote agent orchestrator wants to call the workspace agent as another agent rather than as a tool host

Recommendation:

- ship REST + MCP first
- add A2A later only after the note/canvas contracts are stable

## 8. Backend architecture

Add a separate knowledge-workspace backend surface instead of overloading the current dashboard routes.

Suggested new backend area:

- `src/am_server/routes/workspace.py`
  - note CRUD
  - canvas CRUD
  - backlink graph
  - saved searches
  - workspace search
  - agent connection registry
  - agent run endpoints

Suggested service layer:

- `src/agentic_memory/workspace/`
  - vault filesystem abstraction
  - markdown parsing / backlink extraction
  - canvas serialization
  - derived indexing
  - agent capability registry

Suggested shell proxy additions:

- `desktop_shell/app.py`
  - proxy `/api/workspace/*`
  - keep auth and backend URL handling in Python, as the current dashboard already does

## 9. Frontend architecture

Extend the existing `am-dashboard` package instead of bolting on a second frontend.

Suggested new frontend areas:

- `packages/am-dashboard/src/features/workspace/`
  - vault tree
  - note editor
  - canvas
  - agent panel
  - search panel

Suggested approach:

- keep the current `App.tsx` shell and nav concept
- split the workspace feature into dedicated components instead of growing the current monolith forever
- continue using typed contracts like `dashboard-types.ts`, but introduce separate workspace contract files so operator telemetry types do not get mixed with note-workspace types

## 10. Phased delivery plan

### Phase 0: architecture spike

Goal:

- prove the repo can host the new workspace without destabilizing the current dashboard

Deliverables:

- architecture decision record
- sample vault layout
- first-party canvas embedded in `am-dashboard`
- note editor placeholder with markdown file load/save
- final storage decision for vault root and derived index location

### Phase 1: markdown vault MVP

Goal:

- notes feel real and portable before we add heavy agent behavior

Deliverables:

- vault root configuration
- note list / tree
- markdown note CRUD
- frontmatter support
- backlinks and wikilink parsing
- full-text search
- basic recent note history

Acceptance:

- user can open a vault, create notes, rename notes, link notes, and search notes

### Phase 2: Obsidian-style canvas MVP

Goal:

- ship the visual workspace

Deliverables:

- first-party `agentic_canvas` canvas
- note cards as nodes
- edges between nodes
- pan / zoom / minimap / selection
- open note from canvas
- create node from note, search result, or URL
- canvas persistence as JSON

Acceptance:

- user can organize notes spatially and reopen the same canvas later with stable links

### Phase 3: built-in workspace agent

Goal:

- make the workspace agent useful without making it dangerous

Deliverables:

- right-rail agent panel
- context scoping controls
- workspace search + note read tools
- draft note / update note actions with preview
- canvas layout and clustering actions
- action history for traceability

Acceptance:

- user can ask the agent to read the current workspace and produce useful edits or canvas actions with reviewable output

### Phase 4: outside agent connections

Goal:

- allow other agent systems to use the workspace safely

Deliverables:

- workspace API keys
- permission scopes
- REST endpoints
- streaming updates or webhook callbacks
- MCP server additions for notes, canvases, and agent actions

Acceptance:

- an outside agent can read notes, search the vault, create draft notes, and update canvas state through a documented contract

### Phase 5: advanced collaboration and richer editing

Goal:

- improve multi-user and richer content workflows after the core system is stable

Possible deliverables:

- BlockSuite-backed richer editor
- multi-user collaboration
- comment threads
- presence
- embedded blocks inside canvas cards
- import/export for Logseq and AFFiNE-inspired richer assets

## 11. Integration points with existing Agentic Memory capabilities

This feature should reuse the product's existing strengths instead of rebuilding them.

Reuse candidates:

- retrieval and search infrastructure for note search and agent context assembly
- graph relationships for backlinks, entities, and note-to-note edges
- MCP server infrastructure for external-agent access
- product-state or event logging patterns for agent action audit trails

Important boundary:

- the operator dashboard and the knowledge workspace are different domains
- do not overload the existing OpenClaw metrics models with note-workspace behavior

## 12. Risks and mitigations

### Risk: choosing the wrong base project

Mitigation:

- use Logseq and AFFiNE as references, not as hard forks
- keep the implementation native to the current repo

### Risk: markdown fidelity gets broken by a rich editor

Mitigation:

- keep markdown as the canonical note format in v1
- treat richer editor state as optional or derived until proven stable

### Risk: external agents can damage user content

Mitigation:

- add permission scopes
- default to read-only for new external agent connections
- require preview / confirmation for broad writes
- audit every mutation

### Risk: canvas becomes a second disconnected feature

Mitigation:

- every canvas node should reference a real workspace object
- avoid dead-end visual objects with no durable meaning unless explicitly labeled as freeform scratch items

### Risk: monolithic frontend growth

Mitigation:

- split the workspace into isolated feature modules now
- do not keep adding more views to one giant `App.tsx`

## 13. Recommended immediate next actions

1. Keep the native repo feature direction:
   - markdown-first vault
   - first-party `agentic_canvas`
   - reviewable first-party agent actions
   - MCP/A2A only after the workspace contracts stabilize
2. Harden the existing Phase 0/1 implementation:
   - autosave or dirty-state feedback
   - canvas-side note picker
   - board-switching protection for unsaved canvas edits
3. Finish the graph publication contract:
   - publish review dialog
   - connector intent capture
   - Neo4j projection for approved board artifacts
4. Keep the API contract aligned with the implemented workspace routes:
   - notes
   - boards/canvases
   - local graph views
   - canvas chat and note-edit agent proxy
   - future external agent auth scopes

## 14. Source notes

Primary sources reviewed for this plan:

- Logseq repo and docs
  - https://github.com/logseq/logseq
  - https://blog.logseq.com/whiteboards-and-queries-for-everybody/
- AFFiNE and BlockSuite
  - https://github.com/toeverything/AFFiNE
  - https://github.com/toeverything/blocksuite
  - https://blocksuite.io/components/editors/edgeless-editor.html
- SilverBullet
  - https://github.com/silverbulletmd/silverbullet
- AppFlowy
  - https://github.com/AppFlowy-IO/AppFlowy
- External agent interoperability
  - https://github.com/modelcontextprotocol/modelcontextprotocol
  - https://a2a-protocol.org/latest/
- Canvas implementation options
  - https://reactflow.dev/
  - https://github.com/tldraw/tldraw
